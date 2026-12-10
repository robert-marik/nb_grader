import { JupyterFrontEnd, JupyterFrontEndPlugin } from '@jupyterlab/application';
import { ICommandPalette, MainAreaWidget } from '@jupyterlab/apputils';
import { URLExt } from '@jupyterlab/coreutils';
import { INotebookTracker } from '@jupyterlab/notebook';
import { IRenderMimeRegistry } from '@jupyterlab/rendermime';
import { ServerConnection } from '@jupyterlab/services';

const CMD = 'nbcheck:check';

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
    const setRunning = (value: boolean) => {
      running = value;
      app.commands.notifyCommandChanged(CMD);
    };

    app.commands.addCommand(CMD, {
      label: 'Zkontrolovat notebook (AI)',
      caption: 'Pošle otevřený notebook ke kontrole jazykovým modelem',
      isEnabled: () => !running && tracker.currentWidget !== null,
      execute: async () => {
        const panel = tracker.currentWidget;
        if (!panel) {
          return;
        }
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

        await show('*Kontroluji… může to trvat i minutu.*');
        setRunning(true);
        try {
          const settings = ServerConnection.makeSettings();
          const res = await ServerConnection.makeRequest(
            URLExt.join(settings.baseUrl, 'nbcheck'),
            {
              method: 'POST',
              // Current state, including unsaved changes.
              body: JSON.stringify({ path: panel.context.path, notebook: panel.context.model.toJSON() })
            },
            settings
          );
          const text = await res.text();
          await show(res.ok ? text : `**Kontrola selhala**\n\n\`\`\`text\n${text}\n\`\`\``);
        } catch (err) {
          await show(`**Kontrola selhala**\n\n\`\`\`text\n${err}\n\`\`\``);
        } finally {
          setRunning(false);
        }
      }
    });
    palette?.addItem({ command: CMD, category: 'Kontrola' });
  }
};

export default plugin;
