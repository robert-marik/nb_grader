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
import { INotebookTracker, NotebookPanel } from '@jupyterlab/notebook';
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

// May my shares be in the public list: the hub admin adds the user to the unix group verejne (GET /nbcheck/seznam).
async function approved(): Promise<boolean> {
  const settings = ServerConnection.makeSettings();
  try {
    const res = await ServerConnection.makeRequest(URLExt.join(settings.baseUrl, 'nbcheck', 'seznam'), {}, settings);
    return res.ok && (await res.json()).povoleno === true;
  } catch {
    return false;
  }
}
const WAITING = 'Do seznamu se notebook dostane, až váš účet schválí správce hubu. Do té doby ho uvidí jen ten, kdo má odkaz.';

// Notebook metadata shown by the tljh service verejne.py: title, authors [{name}], keywords [str],
// verejne {cesta: "sdilene/<name>-<32 hex>/X.ipynb" (the shared copy), seznam: bool (in the public list)}.
type Meta = { title: string; authors: string; keywords: string; seznam: boolean }; // authors, keywords: comma separated
type Share = { cesta?: string; seznam?: boolean };

const names = (value: unknown): string =>
  (Array.isArray(value) ? value : typeof value === 'string' ? value.split(',') : [])
    .map(v => String(v && typeof v === 'object' ? (v as { name?: string }).name ?? '' : v).trim())
    .filter(Boolean)
    .join(', ');
const split = (text: string) => text.split(',').map(s => s.trim()).filter(Boolean);
const shareOf = (meta: unknown): Share => (meta && typeof meta === 'object' ? (meta as Share) : {});
// ~/sdilene -> /srv/verejne/sdilene/<user>; one share = one folder <name>-<32 hex> (the code makes the URL unguessable)
const SHARE = /^sdilene\/([^/]+-)?[0-9a-f]{32}\/[^/]+\.ipynb$/;
const SHARE_DIR = /^(.+-)?[0-9a-f]{32}$/;

class MetaForm extends Widget implements Dialog.IBodyWidget<Meta> {
  private inputs = {} as Record<'title' | 'authors' | 'keywords', HTMLInputElement>;
  private listed = document.createElement('input');
  constructor(meta: Meta, ok: boolean) {
    super();
    const check = document.createElement('label');
    check.style.cssText = 'display:flex;gap:8px;align-items:center;margin-bottom:16px';
    this.listed.type = 'checkbox';
    this.listed.checked = meta.seznam;
    check.append(this.listed, 'Zobrazit v seznamu zveřejněných notebooků (jinak ho uvidí jen ten, kdo má odkaz)');
    this.node.append(check);
    if (!ok) {
      const note = document.createElement('p');
      note.textContent = WAITING;
      note.style.cssText = 'margin:-8px 0 16px;color:var(--jp-ui-font-color2)';
      this.node.append(note);
    }
    const fields: ['title' | 'authors' | 'keywords', string, string][] = [
      ['title', 'Název', 'Logistický růst'],
      ['authors', 'Autoři (oddělte čárkou)', 'Jan Novák, Eva Dvořáková'],
      ['keywords', 'Klíčová slova (oddělte čárkou)', 'ODE, ekologie']
    ];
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
    this.node.style.cssText = 'min-width:28em;max-width:36em';
  }
  getValue(): Meta {
    const v = (k: 'title' | 'authors' | 'keywords') => this.inputs[k].value.trim();
    return { title: v('title'), authors: v('authors'), keywords: v('keywords'), seznam: this.listed.checked };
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

    // Public notebooks service of the hub (tljh verejne.py): list of public notebooks; menu MENDELU.
    const PUBLIC = PageConfig.getOption('hubPrefix').replace(/hub\/$/, '') + 'services/verejne/';
    app.commands.addCommand('nbcheck:public', {
      label: 'Zveřejněné notebooky',
      caption: 'Seznam notebooků zveřejněných na tomto hubu (otevře se v nové záložce)',
      execute: () => window.open(PUBLIC, '_blank')
    });
    palette?.addItem({ command: 'nbcheck:public', category: 'MENDELU' });

    // Sharing (verejne.py): MENDELU -> Vlastnosti notebooku…, Sdílet…, Zrušit sdílení, Moje sdílené notebooky.
    const contents = app.serviceManager.contents;
    const user = PageConfig.getOption('hubUser');
    const seg = (path: string) => path.split('/').map(encodeURIComponent).join('/');
    const urlOf = (path: string) => new URL(PUBLIC + seg(`sdilene/${user}/${path.slice('sdilene/'.length)}`), location.href).href;
    const exists = async (path?: string) => {
      try {
        return path ? await contents.get(path, { content: true }) : null;
      } catch {
        return null;
      }
    };

    // Form with the list checkbox, title, authors and keywords, without editing JSON; saves the notebook.
    const editMeta = async (panel: NotebookPanel, title: string, ok: string, seznam?: boolean): Promise<boolean> => {
      const model = panel.model!;
      const share = shareOf(model.getMetadata('verejne'));
      const res = await showDialog({
        title,
        body: new MetaForm({
          title: String(model.getMetadata('title') ?? ''),
          authors: names(model.getMetadata('authors')),
          keywords: names(model.getMetadata('keywords')),
          seznam: seznam ?? share.seznam === true
        }, await approved()),
        focusNodeSelector: 'input[type=text], input:not([type])',
        buttons: [Dialog.cancelButton({ label: 'Zrušit' }), Dialog.okButton({ label: ok })]
      });
      if (!res.button.accept || !res.value) {
        return false;
      }
      const { authors, keywords } = res.value;
      const set = (key: string, value: unknown, empty: boolean) =>
        empty ? model.deleteMetadata(key) : model.setMetadata(key, value as any);
      set('title', res.value.title, !res.value.title);
      set('authors', split(authors).map(name => ({ name })), !split(authors).length);
      set('keywords', split(keywords), !split(keywords).length);
      model.setMetadata('verejne', { ...share, seznam: res.value.seznam });
      await panel.context.save();
      return true;
    };

    const showLink = async (
      url: string,
      note = '',
      title = 'Odkaz na sdílený notebook',
      about = 'Kdo má odkaz, uvidí notebook i bez přihlášení. QR kód je na stránce (tlačítko QR kód).'
    ) => {
      const body = document.createElement('div');
      const link = document.createElement('input');
      link.className = 'jp-mod-styled';
      link.readOnly = true;
      link.value = url;
      link.style.cssText = 'display:block;width:100%;box-sizing:border-box;margin-bottom:12px';
      link.onfocus = () => link.select();
      const text = document.createElement('p');
      text.textContent = `${about} ${note}`;
      body.append(link, text);
      body.style.maxWidth = '36em';
      const res = await showDialog({
        title,
        body: new Widget({ node: body }),
        buttons: [
          Dialog.cancelButton({ label: 'Zavřít' }),
          Dialog.createButton({ label: 'Kopírovat' }),
          Dialog.okButton({ label: 'Otevřít' })
        ]
      });
      if (res.button.label === 'Kopírovat') {
        copy(url);
      } else if (res.button.accept) {
        window.open(url, '_blank');
      }
    };
    const copy = (url: string) => {
      Clipboard.copyToSystem(url);
      Notification.success('Odkaz je ve schránce.', { autoClose: 3000 });
    };

    // Delete the folder of a share (its files first: the server refuses to delete a non-empty folder).
    const unshare = async (path: string) => {
      const dir = path.slice(0, path.lastIndexOf('/'));
      const listing = await contents.get(dir, { content: true });
      for (const item of listing.content as { path: string }[]) {
        await contents.delete(item.path);
      }
      await contents.delete(dir);
    };

    app.commands.addCommand('nbcheck:metadata', {
      label: 'Vlastnosti notebooku…',
      caption: 'Název, autoři, klíčová slova a zařazení do seznamu (bez úprav JSONu)',
      isEnabled: () => tracker.currentWidget !== null,
      execute: () => tracker.currentWidget && editMeta(tracker.currentWidget, 'Vlastnosti notebooku', 'Uložit')
    });

    app.commands.addCommand('nbcheck:share', {
      label: 'Sdílet…',
      caption: 'Kopie notebooku na adrese bez přihlášení (odkaz, QR kód), volitelně i v seznamu zveřejněných',
      isEnabled: () => tracker.currentWidget !== null,
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel?.model) {
          return;
        }
        if (SHARE.test(panel.context.path)) {
          // the shared copy itself: changes go live on save
          const dirty = panel.model.dirty ? 'Notebook má neuložené změny, stránka ukazuje uloženou verzi.' : '';
          return showLink(urlOf(panel.context.path), `Toto je sdílená kopie, uložené změny se ukážou hned. ${dirty}`);
        }
        const old = shareOf(panel.model.getMetadata('verejne')).cesta;
        let copyModel = old && SHARE.test(old) ? await exists(old) : null;
        if (copyModel && copyModel.name !== panel.context.path.split('/').pop()) {
          // imported or duplicated notebook (or a renamed original) still points at an existing share
          const res = await showDialog({
            title: 'Notebook už je sdílený',
            body: `Tento notebook ukazuje na sdílení ~/${old}. Aktualizovat to sdílení (odkaz zůstane), nebo sdílet jako nový notebook s novým odkazem?`,
            buttons: [
              Dialog.cancelButton({ label: 'Zrušit' }),
              Dialog.createButton({ label: 'Sdílet jako nový' }),
              Dialog.okButton({ label: 'Aktualizovat' })
            ]
          });
          if (res.button.label === 'Sdílet jako nový') {
            copyModel = null;
          } else if (!res.button.accept) {
            return;
          }
        }
        const copyListed = copyModel ? shareOf((copyModel.content as any)?.metadata?.verejne).seznam === true : undefined;
        if (!(await editMeta(panel, copyModel ? 'Aktualizovat sdílený notebook' : 'Sdílet notebook',
                             copyModel ? 'Aktualizovat' : 'Sdílet', copyListed))) {
          return;
        }
        const name = panel.context.path.split('/').pop()!;
        const target = copyModel ? old! : `sdilene/${name.replace(/\.ipynb$/, '')}-${crypto.randomUUID().replace(/-/g, '')}/${name}`;
        try {
          if (!copyModel) {
            await contents.save(target.slice(0, target.lastIndexOf('/')), { type: 'directory' });
          }
          panel.model.setMetadata('verejne', { ...shareOf(panel.model.getMetadata('verejne')), cesta: target });
          // current state, including unsaved changes
          const nb = panel.model.toJSON() as any;
          delete nb.metadata?.verejne?.cesta; // a downloaded copy must not point at (and later overwrite) this share
          await contents.save(target, { type: 'notebook', format: 'json', content: nb });
          await panel.context.save();
        } catch (err) {
          await showErrorMessage(
            'Sdílení se nepovedlo',
            `Kopii se nepodařilo uložit do ~/${target}. Chybí-li složka ~/sdilene, zastavte a znovu spusťte server (File → Hub Control Panel), složka se založí.\n\n${err}`
          );
          return;
        }
        await showLink(urlOf(target), copyModel ? 'Sdílená kopie je aktualizovaná, odkaz zůstává stejný.'
          : 'Po změnách notebooku stačí znovu Sdílet…, odkaz zůstane stejný. Přehled: MENDELU → Moje sdílené notebooky.');
      }
    });

    app.commands.addCommand('nbcheck:unshare', {
      label: 'Zrušit sdílení',
      caption: 'Smaže sdílenou kopii otevřeného notebooku, odkaz přestane fungovat',
      isEnabled: () => tracker.currentWidget !== null,
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel?.model) {
          return;
        }
        const isCopy = SHARE.test(panel.context.path);
        const target = isCopy ? panel.context.path : shareOf(panel.model.getMetadata('verejne')).cesta;
        if (!target || !SHARE.test(target) || !(await exists(target))) {
          return showErrorMessage('Zrušit sdílení', 'Tento notebook není sdílený.');
        }
        const res = await showDialog({
          title: 'Zrušit sdílení?',
          body: `Sdílená kopie ~/${target} se smaže a odkaz přestane fungovat.`,
          buttons: [Dialog.cancelButton({ label: 'Ne' }), Dialog.warnButton({ label: 'Zrušit sdílení' })]
        });
        if (!res.button.accept) {
          return;
        }
        await unshare(target);
        if (isCopy) {
          panel.dispose();
        } else {
          panel.model.deleteMetadata('verejne');
          await panel.context.save();
        }
        Notification.success('Sdílení je zrušené.', { autoClose: 3000 });
      }
    });

    // Overview of my shares: link, list on/off, edit, unshare. Reads every shared notebook.
    // ponytail: downloads whole notebooks for their metadata, fine for tens of shares
    app.commands.addCommand('nbcheck:shares', {
      label: 'Moje sdílené notebooky',
      caption: 'Přehled všeho, co sdílíte: odkazy, zařazení do seznamu, zrušení sdílení',
      execute: () => {
        const content = new Widget();
        content.node.style.cssText = 'padding:16px;overflow:auto';
        const widget = new MainAreaWidget({ content });
        widget.title.label = 'Moje sdílené notebooky';
        widget.title.closable = true;
        const el = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', css = '') => {
          const e = document.createElement(tag);
          e.textContent = text;
          e.style.cssText = css;
          return e;
        };
        const button = (label: string, onclick: () => unknown, warn = false) => {
          const b = el('button', label);
          b.className = `jp-Button jp-mod-styled ${warn ? 'jp-mod-warn' : 'jp-mod-reject'}`;
          b.style.margin = '2px';
          b.onclick = async () => {
            try {
              await onclick();
            } catch (err) {
              await showErrorMessage('Chyba', String(err));
            }
          };
          return b;
        };
        const load = async () => {
          content.node.replaceChildren(el('p', 'Načítám…'));
          const [dirs, ok] = await Promise.all([exists('sdilene'), approved()]);
          if (!dirs) {
            content.node.replaceChildren(
              el('p', 'Chybí složka ~/sdilene. Zastavte a znovu spusťte server (File → Hub Control Panel), složka se založí.')
            );
            return;
          }
          const files: any[] = [];
          for (const dir of dirs.content as any[]) {
            if (dir.type === 'directory' && SHARE_DIR.test(dir.name)) {
              for (const f of ((await exists(dir.path))?.content ?? []) as any[]) {
                if (SHARE.test(f.path)) {
                  files.push(await contents.get(f.path, { content: true }));
                }
              }
            }
          }
          files.sort((a, b) => b.last_modified.localeCompare(a.last_modified));
          const head = el('p', files.length ? '' : 'Zatím nic nesdílíte. Otevřete notebook a zvolte MENDELU → Sdílet….');
          head.append(button('Obnovit', load));
          const table = el('table', '', 'border-collapse:collapse;width:100%');
          const tr = el('tr');
          for (const h of ['Notebook', 'V seznamu', 'Změněno', '']) {
            tr.append(el('th', h, 'text-align:left;padding:6px;border-bottom:1px solid var(--jp-border-color1)'));
          }
          table.append(tr);
          for (const f of files) {
            const meta = f.content?.metadata ?? {};
            const listed = shareOf(meta.verejne).seznam === true;
            const row = el('tr');
            const cell = (child: Node | string) => {
              const td = el('td', '', 'padding:6px;border-bottom:1px solid var(--jp-border-color2);vertical-align:top');
              td.append(child);
              row.append(td);
              return td;
            };
            const name = el('div', meta.title || f.name, 'font-weight:600');
            cell(name).append(el('div', `~/${f.path}`, 'color:var(--jp-ui-font-color2);font-size:var(--jp-ui-font-size0)'));
            cell(listed ? (ok ? 'ano' : 'čeká na schválení') : 'jen odkazem').title = listed && !ok ? WAITING : '';
            cell(new Date(f.last_modified).toLocaleString('cs'));
            const actions = cell('');
            actions.append(
              button('Otevřít stránku', () => window.open(urlOf(f.path), '_blank')),
              button('Kopírovat odkaz', () => copy(urlOf(f.path))),
              button('Upravit', () => app.commands.execute('docmanager:open', { path: f.path })),
              button(listed ? 'Jen odkazem' : 'Do seznamu', async () => {
                f.content.metadata = { ...meta, verejne: { ...shareOf(meta.verejne), seznam: !listed } };
                await contents.save(f.path, { type: 'notebook', format: 'json', content: f.content });
                await load();
              }),
              button('Zrušit sdílení', async () => {
                const res = await showDialog({
                  title: 'Zrušit sdílení?',
                  body: `Sdílená kopie ~/${f.path} se smaže a odkaz přestane fungovat.`,
                  buttons: [Dialog.cancelButton({ label: 'Ne' }), Dialog.warnButton({ label: 'Zrušit sdílení' })]
                });
                if (res.button.accept) {
                  await unshare(f.path);
                  await load();
                }
              }, true)
            );
            table.append(row);
          }
          content.node.replaceChildren(head, ...(files.length ? [table] : []));
        };
        app.shell.add(widget, 'main');
        void load();
      }
    });
    // GitHub gist under the user's own account. The token stays on the server (nbcheck/gist, ~/.config/nbcheck);
    // notebook metadata gist {id, soubor: file name in the gist, verejny: public} lets a repeated publish update it.
    type Gist = { id?: string; soubor?: string; verejny?: boolean };
    const gistApi = async (method: string, body?: unknown): Promise<any> => {
      const settings = ServerConnection.makeSettings();
      const res = await ServerConnection.makeRequest(
        URLExt.join(settings.baseUrl, 'nbcheck', 'gist'),
        { method, body: body === undefined ? undefined : JSON.stringify(body) },
        settings
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.message || `Chyba serveru ${res.status}`);
      }
      return data;
    };
    const askToken = async (): Promise<boolean> => {
      const body = document.createElement('div');
      body.style.maxWidth = '36em';
      const help = document.createElement('p');
      help.append('Gisty se ukládají pod vaším účtem na GitHubu. Vytvořte token s oprávněním ');
      help.append(Object.assign(document.createElement('b'), { textContent: 'gist' }), ' (');
      help.append(Object.assign(document.createElement('a'), {
        href: 'https://github.com/settings/tokens/new?scopes=gist&description=Jupyter%20MENDELU',
        target: '_blank',
        textContent: 'vytvořit token na GitHubu',
        style: 'text-decoration:underline'
      }), ') a vložte ho sem. Token zůstane uložený na serveru ve vašem domovském adresáři. Prázdné pole token smaže.');
      const input = document.createElement('input');
      input.type = 'password';
      input.className = 'jp-mod-styled';
      input.placeholder = 'ghp_…';
      input.style.cssText = 'display:block;width:100%;box-sizing:border-box;margin-top:12px';
      body.append(help, input);
      const res = await showDialog({
        title: 'GitHub token',
        body: new Widget({ node: body }),
        focusNodeSelector: 'input',
        buttons: [Dialog.cancelButton({ label: 'Zrušit' }), Dialog.okButton({ label: 'Uložit' })]
      });
      if (!res.button.accept) {
        return false;
      }
      try {
        const { login } = await gistApi('PUT', { token: input.value });
        Notification.success(login ? `Gisty se budou ukládat pod účtem ${login}.` : 'Token je smazaný.', { autoClose: 4000 });
        return Boolean(login);
      } catch (err) {
        await showErrorMessage('GitHub token', (err as Error).message);
        return false;
      }
    };

    app.commands.addCommand('nbcheck:gist-token', {
      label: 'GitHub token…',
      caption: 'Token pro Zveřejnit jako gist (prázdný = smazat)',
      execute: askToken
    });

    app.commands.addCommand('nbcheck:gist', {
      label: 'Zveřejnit jako gist…',
      caption: 'Uloží notebook jako GitHub gist pod vaším účtem; znovu zveřejnit = aktualizovat stejný gist',
      isEnabled: () => tracker.currentWidget !== null,
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel?.model) {
          return;
        }
        try {
          if (!(await gistApi('GET')).login && !(await askToken())) {
            return;
          }
          const name = panel.context.path.split('/').pop()!;
          const old = shareOf(panel.model.getMetadata('gist')) as Gist;
          let id = typeof old.id === 'string' ? old.id : undefined;
          let pub = old.verejny === true;
          if (id && old.soubor && old.soubor !== name) {
            // imported or duplicated notebook (or a renamed original) still points at a gist
            const res = await showDialog({
              title: 'Notebook už je zveřejněný jako gist',
              body: `Tento notebook ukazuje na gist se souborem ${old.soubor}. Aktualizovat ten gist, nebo vytvořit nový?`,
              buttons: [
                Dialog.cancelButton({ label: 'Zrušit' }),
                Dialog.createButton({ label: 'Nový gist' }),
                Dialog.okButton({ label: 'Aktualizovat' })
              ]
            });
            if (res.button.label === 'Nový gist') {
              id = undefined;
            } else if (!res.button.accept) {
              return;
            }
          }
          if (!id) {
            // radios inside a wrapper: the dialog lays out its body node itself, so the rows must be its children
            const form = document.createElement('div');
            form.style.maxWidth = '36em';
            const radio = (label: string, note: string, checked: boolean) => {
              const row = document.createElement('label');
              row.style.cssText = 'display:flex;gap:8px;align-items:flex-start;margin-bottom:12px;cursor:pointer';
              const input = Object.assign(document.createElement('input'), { type: 'radio', name: 'nbcheck-gist', checked });
              input.style.cssText = 'appearance:auto;flex:none;width:16px;height:16px;margin:3px 0 0;accent-color:var(--jp-brand-color1)';
              const text = document.createElement('span');
              text.append(Object.assign(document.createElement('b'), { textContent: label }), document.createElement('br'), note);
              row.append(input, text);
              form.append(row);
              return input;
            };
            radio('Tajný gist', 'Najde ho jen ten, kdo má odkaz. Na vašem profilu GitHubu není vidět.', true);
            const box = radio('Veřejný gist', 'Uvidí ho každý na vašem profilu GitHubu a ve vyhledávání.', false);
            form.append(
              Object.assign(document.createElement('p'), {
                textContent: 'Veřejný gist už nejde změnit zpět na tajný.',
                style: 'color:var(--jp-ui-font-color2);margin:0'
              })
            );
            const res = await showDialog({
              title: 'Zveřejnit jako gist',
              body: new Widget({ node: form }),
              buttons: [Dialog.cancelButton({ label: 'Zrušit' }), Dialog.okButton({ label: 'Zveřejnit' })]
            });
            if (!res.button.accept) {
              return;
            }
            pub = box.checked;
          }
          // current state, including unsaved changes; without our metadata (a downloaded copy must not point here)
          const nb = panel.model.toJSON() as any;
          delete nb.metadata?.gist;
          delete nb.metadata?.verejne;
          const res = await gistApi('POST', { notebook: nb, name, public: pub, id, old: old.soubor });
          panel.model.setMetadata('gist', { id: res.id, soubor: name, verejny: res.public });
          await panel.context.save();
          await showLink(
            res.url,
            `${id === res.id ? 'Gist je aktualizovaný, odkaz zůstává stejný.' : ''} Po změnách notebooku stačí znovu Zveřejnit jako gist….`,
            'Notebook je zveřejněný jako gist',
            `${res.public ? 'Veřejný gist' : 'Tajný gist: najde ho jen ten, kdo má odkaz'}. Náhled i na https://nbviewer.org/gist/${res.id}.`
          );
        } catch (err) {
          await showErrorMessage('Zveřejnění jako gist se nepovedlo', (err as Error).message);
        }
      }
    });

    for (const command of ['nbcheck:metadata', 'nbcheck:share', 'nbcheck:unshare', 'nbcheck:shares', 'nbcheck:gist', 'nbcheck:gist-token']) {
      palette?.addItem({ command, category: 'MENDELU' });
    }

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
