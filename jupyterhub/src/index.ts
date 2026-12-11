import { JupyterFrontEnd, JupyterFrontEndPlugin } from '@jupyterlab/application';
import {
  Clipboard,
  Dialog,
  ICommandPalette,
  MainAreaWidget,
  Notification,
  showDialog,
  showErrorMessage
} from '@jupyterlab/apputils';
import { PageConfig, URLExt } from '@jupyterlab/coreutils';
import { INotebookTracker } from '@jupyterlab/notebook';
import { IRenderMimeRegistry } from '@jupyterlab/rendermime';
import { ServerConnection } from '@jupyterlab/services';
import { Widget } from '@lumino/widgets';

const CMD = 'nbcheck:check'; // args {slot?: number}: slot = index into the model list, none = default model
const RELOAD = 'nbcheck:reload-models';
const TITLE = 'Zkontrolovat notebook pro předmět DMP';
const LOADING = 'Načítám seznam modelů…';
// Placeholder of the chat Model field in NBI → Settings (NBI 6.3, English and cs_CZ).
const MODEL_FIELD = ['Model (must support streaming)', 'Model (musí podporovat streamování)'];

async function request(init: RequestInit): Promise<{ ok: boolean; text: string }> {
  const settings = ServerConnection.makeSettings();
  const res = await ServerConnection.makeRequest(URLExt.join(settings.baseUrl, 'nbcheck'), init, settings);
  return { ok: res.ok, text: await res.text() };
}

// Notebook metadata shown by the tljh service verejne.py: title, authors [{name}], keywords [str].
type Meta = { title: string; authors: string; keywords: string }; // authors, keywords: comma separated

const names = (value: unknown): string =>
  (Array.isArray(value) ? value : typeof value === 'string' ? value.split(',') : [])
    .map(v => String(v && typeof v === 'object' ? (v as { name?: string }).name ?? '' : v).trim())
    .filter(Boolean)
    .join(', ');
const split = (text: string) => text.split(',').map(s => s.trim()).filter(Boolean);

class MetaForm extends Widget implements Dialog.IBodyWidget<Meta> {
  private inputs: Record<keyof Meta, HTMLInputElement>;
  constructor(meta: Meta) {
    super();
    const fields: [keyof Meta, string, string][] = [
      ['title', 'Název', 'Logistický růst'],
      ['authors', 'Autoři (oddělte čárkou)', 'Jan Novák, Eva Dvořáková'],
      ['keywords', 'Klíčová slova (oddělte čárkou)', 'ODE, ekologie']
    ];
    this.inputs = {} as Record<keyof Meta, HTMLInputElement>;
    for (const [key, label, example] of fields) {
      const row = document.createElement('label');
      row.style.cssText = 'display:block;margin-bottom:12px';
      const input = document.createElement('input');
      input.className = 'jp-mod-styled';
      input.style.cssText = 'display:block;width:100%;box-sizing:border-box;margin-top:4px';
      input.placeholder = `např. ${example}`;
      input.value = meta[key];
      row.append(label, input);
      this.node.append(row);
      this.inputs[key] = input;
    }
    this.node.style.minWidth = '28em';
  }
  getValue(): Meta {
    const v = (k: keyof Meta) => this.inputs[k].value.trim();
    return { title: v('title'), authors: v('authors'), keywords: v('keywords') };
  }
}

const plugin: JupyterFrontEndPlugin<void> = {
  id: 'nbcheck:plugin',
  autoStart: true,
  requires: [INotebookTracker, IRenderMimeRegistry],
  optional: [ICommandPalette],
  activate: (
    app: JupyterFrontEnd,
    tracker: INotebookTracker,
    rendermime: IRenderMimeRegistry,
    palette: ICommandPalette | null
  ) => {
    let running = false;
    let models: string[] = [];
    let defaultModel = '';
    let status = '';
    const notify = () => {
      app.commands.notifyCommandChanged();
      document.querySelectorAll<HTMLSelectElement>('select.nbcheck-models').forEach(fill);
    };

    // Dropdown under the Model field of NBI → Settings; NBI itself has only a text input there.
    const fill = (select: HTMLSelectElement) => {
      const input = select.previousElementSibling as HTMLInputElement;
      const labels = models.length ? ['— vyberte model —', ...models] : [status || 'Seznam modelů není k dispozici'];
      select.replaceChildren(...labels.map((label, i) => new Option(label, models.length && i ? label : '')));
      select.disabled = !models.length;
      select.value = models.includes(input.value) ? input.value : '';
    };
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!;
    new MutationObserver(() => {
      for (const input of document.querySelectorAll<HTMLInputElement>('input[placeholder^="Model ("]:not([data-nbcheck])')) {
        if (!MODEL_FIELD.includes(input.placeholder)) {
          continue;
        }
        input.dataset.nbcheck = '1';
        const select = document.createElement('select');
        select.className = 'jp-mod-styled nbcheck-models';
        select.title = 'Modely Gemini dostupné pro váš API klíč (po uložení klíče otevřete nastavení znovu)';
        select.onchange = () => {
          if (select.value) {
            // React-controlled input: native setter + input event, so NBI's onChange sees it.
            setValue.call(input, select.value);
            input.dispatchEvent(new Event('input', { bubbles: true }));
          }
        };
        input.after(select);
        fill(select);
        if (!models.length && status !== LOADING) {
          void loadModels(); // e.g. key saved since the last attempt
        }
      }
    }).observe(document.body, { childList: true, subtree: true });

    // Gemini models available for the student's key; the menu shows them in slots (see schema/plugin.json).
    const loadModels = async () => {
      models = [];
      status = LOADING;
      notify();
      try {
        const res = await request({ method: 'GET' });
        if (res.ok) {
          const data = JSON.parse(res.text);
          models = data.models;
          defaultModel = data.default;
          status = models.length ? '' : 'Pro váš klíč není dostupný žádný model';
        } else {
          status = res.text.trim().split('\n').pop() || 'Seznam modelů se nepodařilo načíst';
        }
      } catch (err) {
        status = String(err);
      }
      notify();
    };

    app.commands.addCommand(CMD, {
      label: args => {
        if (args.slot === undefined) {
          return TITLE;
        }
        const model = models[args.slot as number] ?? '';
        return model === defaultModel ? `${model} (výchozí)` : model;
      },
      caption: 'Pošle otevřený notebook ke kontrole jazykovým modelem',
      isVisible: args => args.slot === undefined || (args.slot as number) < models.length,
      isEnabled: () => !running && tracker.currentWidget !== null,
      execute: async args => {
        const panel = tracker.currentWidget;
        if (!panel) {
          return;
        }
        const model = args.slot === undefined ? '' : models[args.slot as number];
        // Report is untrusted (sanitized) Markdown with LaTeX, next to the notebook.
        const renderer = rendermime.createRenderer('text/markdown');
        renderer.node.style.overflow = 'auto'; // long report must scroll inside the panel
        renderer.node.style.padding = '0 16px 16px';
        const widget = new MainAreaWidget({ content: renderer });
        widget.title.label = `Kontrola: ${panel.title.label}`;
        widget.title.closable = true;
        app.shell.add(widget, 'main', { ref: panel.id, mode: 'split-right' });
        const show = (md: string) =>
          renderer.renderModel(rendermime.createModel({ data: { 'text/markdown': md } }));

        await show(`*Kontroluji${model ? ` modelem ${model}` : ''}… může to trvat i minutu.*`);
        running = true;
        notify();
        try {
          const res = await request({
            method: 'POST',
            // Current state, including unsaved changes.
            body: JSON.stringify({ path: panel.context.path, notebook: panel.context.model.toJSON(), model })
          });
          await show(res.ok ? res.text : `**Kontrola selhala**\n\n\`\`\`text\n${res.text}\n\`\`\``);
        } catch (err) {
          await show(`**Kontrola selhala**\n\n\`\`\`text\n${err}\n\`\`\``);
        } finally {
          running = false;
          notify();
        }
      }
    });

    app.commands.addCommand(RELOAD, {
      label: () => status || 'Načíst seznam modelů znovu',
      caption: 'Znovu zjistí modely Gemini dostupné pro váš API klíč (např. po jeho nastavení v NBI)',
      execute: loadModels
    });

    palette?.addItem({ command: CMD, category: 'MENDELU' });
    palette?.addItem({ command: RELOAD, category: 'MENDELU' });
    void loadModels();

    // Public notebooks service of the hub (tljh verejne.py): list, sharing by link, metadata; menu MENDELU.
    const PUBLIC = PageConfig.getOption('hubPrefix').replace(/hub\/$/, '') + 'services/verejne/';
    app.commands.addCommand('nbcheck:public', {
      label: 'Zveřejněné notebooky',
      caption: 'Seznam notebooků zveřejněných na tomto hubu (otevře se v nové záložce)',
      execute: () => window.open(PUBLIC, '_blank')
    });
    palette?.addItem({ command: 'nbcheck:public', category: 'MENDELU' });

    // Title, authors and keywords without editing JSON (shown on the public page and in the list).
    const editMeta = async (): Promise<boolean> => {
      const panel = tracker.currentWidget;
      if (!panel?.model) {
        return false;
      }
      const model = panel.model;
      const res = await showDialog({
        title: 'Vlastnosti notebooku',
        body: new MetaForm({
          title: String(model.getMetadata('title') ?? ''),
          authors: names(model.getMetadata('authors')),
          keywords: names(model.getMetadata('keywords'))
        }),
        focusNodeSelector: 'input',
        buttons: [Dialog.cancelButton({ label: 'Zrušit' }), Dialog.okButton({ label: 'Uložit' })]
      });
      if (!res.button.accept || !res.value) {
        return false;
      }
      const { title, authors, keywords } = res.value;
      const set = (key: string, value: unknown, empty: boolean) =>
        empty ? model.deleteMetadata(key) : model.setMetadata(key, value as any);
      set('title', title, !title);
      set('authors', split(authors).map(name => ({ name })), !split(authors).length);
      set('keywords', split(keywords), !split(keywords).length);
      await panel.context.save();
      return true;
    };
    app.commands.addCommand('nbcheck:metadata', {
      label: 'Vlastnosti notebooku…',
      caption: 'Název, autoři a klíčová slova zveřejněného notebooku (bez úprav JSONu)',
      isEnabled: () => tracker.currentWidget !== null,
      execute: editMeta
    });
    palette?.addItem({ command: 'nbcheck:metadata', category: 'MENDELU' });

    // Sharing by link only (verejne.py): ~/odkazem -> /srv/verejne/odkazem/<user> (0711, nobody can list it),
    // notebook in odkazem/<32 hex>/ is served, but never listed. In ~/verejne it is public and listed.
    const seg = (path: string) => path.split('/').map(encodeURIComponent).join('/');
    const TOKEN_DIR = /^odkazem\/[0-9a-f]{32}\//;
    app.commands.addCommand('nbcheck:share-link', {
      label: 'Sdílet odkazem…',
      caption: 'Odkaz a QR kód na notebook bez přihlášení; mimo složku verejne není v seznamu zveřejněných',
      isEnabled: () => tracker.currentWidget !== null,
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel) {
          return;
        }
        let path = panel.context.path;
        let note = panel.context.model.dirty ? 'Notebook má neuložené změny. Stránka ukazuje uloženou verzi.' : '';
        let rel: string;
        let copied = false;
        if (path.startsWith('verejne/')) {
          rel = path.slice('verejne/'.length);
          note = `Notebook je ve složce verejne, je tedy i v seznamu zveřejněných. ${note}`;
        } else if (TOKEN_DIR.test(path)) {
          rel = `odkazem/${PageConfig.getOption('hubUser')}/${path.slice('odkazem/'.length)}`;
        } else {
          // metadata first: they go into the copy (and stay in the original too)
          if (!(await editMeta())) {
            return;
          }
          const dir = `odkazem/${crypto.randomUUID().replace(/-/g, '')}`;
          path = `${dir}/${path.split('/').pop()}`;
          try {
            const contents = app.serviceManager.contents;
            await contents.save(dir, { type: 'directory' });
            // current state, including unsaved changes
            await contents.save(path, { type: 'notebook', format: 'json', content: panel.context.model.toJSON() });
          } catch (err) {
            await showErrorMessage(
              'Sdílení odkazem není dostupné',
              `Kopii se nepodařilo uložit do ~/${dir}. Sdílení odkazem pro váš účet nejspíš nepovolil správce hubu.\n\n${err}`
            );
            return;
          }
          rel = `odkazem/${PageConfig.getOption('hubUser')}/${path.slice('odkazem/'.length)}`;
          copied = true;
          note = `Zkopírováno do ~/${path}. Změny dělejte v této kopii, sdílení dalšího originálu vytvoří nový odkaz. Zrušení sdílení: smazat složku ~/${dir}.`;
        }
        const url = new URL(PUBLIC + seg(rel), location.href).href;
        const body = document.createElement('div');
        const link = document.createElement('input');
        link.className = 'jp-mod-styled';
        link.readOnly = true;
        link.value = url;
        link.style.cssText = 'display:block;width:100%;box-sizing:border-box;margin-bottom:12px';
        link.onfocus = () => link.select();
        const text = document.createElement('p');
        text.textContent = `Kdo má odkaz, uvidí notebook i bez přihlášení. QR kód je na stránce (tlačítko QR kód). ${note}`;
        body.append(link, text);
        body.style.maxWidth = '36em';
        const res = await showDialog({
          title: 'Odkaz na notebook',
          body: new Widget({ node: body }),
          buttons: [
            Dialog.cancelButton({ label: 'Zavřít' }),
            ...(copied ? [] : [Dialog.createButton({ label: 'Vlastnosti…' })]),
            Dialog.createButton({ label: 'Kopírovat' }),
            Dialog.okButton({ label: 'Otevřít' })
          ]
        });
        if (res.button.label === 'Kopírovat') {
          Clipboard.copyToSystem(url);
          Notification.success('Odkaz je ve schránce.', { autoClose: 3000 });
        } else if (res.button.label === 'Vlastnosti…') {
          await editMeta();
        } else if (res.button.accept) {
          window.open(url, '_blank');
        }
      }
    });
    palette?.addItem({ command: 'nbcheck:share-link', category: 'MENDELU' });

    // lab?nbopen=<hub root>services/verejne/raw/X.ipynb (button on a public notebook, see tljh verejne.py):
    // copy the notebook into the user's current folder and open it. Only that service, same origin.
    const url = new URL(location.href);
    const nbopen = url.searchParams.get('nbopen');
    if (nbopen) {
      url.searchParams.delete('nbopen');
      history.replaceState(history.state, '', url); // a page reload must not copy it again
      const target = new URL(nbopen, location.href);
      if (target.origin === location.origin && target.pathname.startsWith(PUBLIC + 'raw/')) {
        // ponytail: decoded path -> file name; names containing '?' or '#' would break
        void app.restored.then(() =>
          app.commands.execute('filebrowser:open-url', { url: decodeURIComponent(target.pathname) })
        );
      }
    }
  }
};

export default plugin;
