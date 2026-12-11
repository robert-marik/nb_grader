import { JupyterFrontEnd, JupyterFrontEndPlugin } from '@jupyterlab/application';
import { ICommandPalette, MainAreaWidget } from '@jupyterlab/apputils';
import { PageConfig, URLExt } from '@jupyterlab/coreutils';
import { INotebookTracker } from '@jupyterlab/notebook';
import { IRenderMimeRegistry } from '@jupyterlab/rendermime';
import { ServerConnection } from '@jupyterlab/services';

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

    palette?.addItem({ command: CMD, category: 'Kontrola' });
    palette?.addItem({ command: RELOAD, category: 'Kontrola' });
    void loadModels();

    // Public notebooks service of the hub (tljh verejne.py): list in File menu, and the button below.
    const PUBLIC = PageConfig.getOption('hubPrefix').replace(/hub\/$/, '') + 'services/verejne/';
    app.commands.addCommand('nbcheck:public', {
      label: 'Zveřejněné notebooky',
      caption: 'Seznam notebooků zveřejněných na tomto hubu (otevře se v nové záložce)',
      execute: () => window.open(PUBLIC, '_blank')
    });
    palette?.addItem({ command: 'nbcheck:public', category: 'Kontrola' });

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
