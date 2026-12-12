import { JupyterFrontEnd } from '@jupyterlab/application';
import { Dialog, ICommandPalette, MainAreaWidget, Notification, showDialog, showErrorMessage } from '@jupyterlab/apputils';
import { PageConfig, URLExt } from '@jupyterlab/coreutils';
import { INotebookTracker, NotebookActions } from '@jupyterlab/notebook';
import { ServerConnection } from '@jupyterlab/services';
import { Widget } from '@lumino/widgets';
import { button, el } from './ui';

// Submitting notebooks to the teachers of a class: tljh service odevzdani.py behind /nbcheck/odevzdani/<route>
// (nbcheck/__init__.py adds this server's hub token). Local copies of versions:
// ~/odevzdani/<class>/<task>/[<student>/]NNN-<state>.ipynb, never overwritten (they may hold the user's edits);
// exact archive copies for nbdime in .../porovnani/, overwritten. Notebook metadata odevzdani {trida, ukol, student?, n?},
// a teacher's comment cell has cell metadata odevzdani {komentar: <teacher>}.

type Trida = { id: string; nazev: string; role: 'student' | 'ucitel'; ukoly: string[] };
type Akce = 'odevzdano' | 'vraceno' | 'splneno';
type Zaznam = { n: number; akce: Akce; kdo: string; cas: string; komentar: string; soubor: boolean };
type Meta = { trida?: string; ukol?: string; student?: string; n?: number };

const STAV: Record<Akce, string> = { odevzdano: 'odevzdáno', vraceno: 'vráceno k přepracování', splneno: 'splněno' };
const BARVA: Record<Akce, string> = { odevzdano: '#fff3cd', vraceno: '#f8d7da', splneno: '#d1e7dd' };
const CELL = 'padding:6px;border-bottom:1px solid var(--jp-border-color2);vertical-align:top;text-align:left';

async function api(route: string, query: Record<string, string | number> = {}, body?: unknown): Promise<any> {
  const settings = ServerConnection.makeSettings();
  const q = new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)])).toString();
  const res = await ServerConnection.makeRequest(
    URLExt.join(settings.baseUrl, 'nbcheck', 'odevzdani', route) + (q ? `?${q}` : ''),
    body === undefined ? {} : { method: 'POST', body: JSON.stringify(body) },
    settings
  );
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.chyba || data.message || `Chyba serveru ${res.status}`);
  }
  return data;
}

const metaOf = (m: unknown): Meta => (m && typeof m === 'object' ? (m as Meta) : {});
const isComment = (cell: any) => Boolean(cell.metadata?.odevzdani?.komentar);

// Locks (nbformat cell metadata editable/deletable, honoured by JupyterLab) only in local working copies:
// a teacher can't change the student's cells (can run them), a student can't change the comments.
// ponytail: a soft lock, anyone editing cell metadata can lift it; the archive and nbdime show any change
function lock(nb: any, role?: Trida['role']) {
  for (const cell of nb.cells) {
    const { editable, deletable, ...rest } = cell.metadata ?? {}; // eslint-disable-line @typescript-eslint/no-unused-vars
    const locked = role !== undefined && isComment(cell) === (role === 'student');
    cell.metadata = locked ? { ...rest, editable: false, deletable: false } : rest;
  }
  return nb;
}
// What goes to the archive: without locks (they depend on who downloads it; nbdime would show them as changes)
const clean = (nb: any) => lock(nb);

export function odevzdani(app: JupyterFrontEnd, tracker: INotebookTracker, palette: ICommandPalette | null) {
  const contents = app.serviceManager.contents;
  const user = PageConfig.getOption('hubUser');
  const current = () => tracker.currentWidget;
  const reviewed = () => Boolean(metaOf(current()?.model?.getMetadata('odevzdani')).student);
  // teacher items (comment, return, accept) only for teachers of some class; students don't see them at all
  let ucitel = false;
  const teacher = () => ucitel;
  void api('tridy')
    .then((tridy: Trida[]) => {
      ucitel = tridy.some(t => t.role === 'ucitel');
      app.commands.notifyCommandChanged();
    })
    .catch(() => undefined); // service down: no teacher items

  // the whole comment cell yellow, also while it is being written (the alert box shows only once rendered)
  document.head.append(el('style', '.nbcheck-komentar { background: var(--jp-warn-color3); border-left: 4px solid var(--jp-warn-color1); }'));
  tracker.widgetAdded.connect((_, panel) => {
    const mark = () => panel.content.widgets.forEach(c => c.toggleClass('nbcheck-komentar', isComment(c.model)));
    void panel.context.ready.then(mark);
    panel.content.modelContentChanged.connect(mark); // cell added, deleted, metadata changed
  });

  const mkdirs = async (path: string) => {
    let dir = '';
    for (const part of path.split('/')) {
      dir = dir ? `${dir}/${part}` : part;
      await contents.save(dir, { type: 'directory' }); // existing directory: no change
    }
  };
  const exists = async (path: string) => {
    try {
      await contents.get(path, { content: false });
      return true;
    } catch {
      return false;
    }
  };
  // Version n of a submission as a local notebook; fresh = overwrite with the archive (for nbdime)
  const download = async (t: Trida, ukol: string, student: string, z: Zaznam, fresh = false): Promise<string> => {
    const dir = ['odevzdani', t.id, ukol, ...(t.role === 'ucitel' ? [student] : []), ...(fresh ? ['porovnani'] : [])].join('/');
    const path = `${dir}/${String(z.n).padStart(3, '0')}-${z.akce}.ipynb`;
    if (fresh || !(await exists(path))) {
      const nb = await api('soubor', { trida: t.id, ukol, student, n: z.n });
      nb.metadata = { ...nb.metadata, odevzdani: t.role === 'ucitel' ? { trida: t.id, ukol, student, n: z.n } : { trida: t.id, ukol } };
      if (!fresh) {
        lock(nb, t.role);
      }
      await mkdirs(dir);
      await contents.save(path, { type: 'notebook', format: 'json', content: nb });
    }
    return path;
  };
  const open = (path: string) => app.commands.execute('docmanager:open', { path });
  const diff = (base: string, remote: string) =>
    window.open(`${PageConfig.getBaseUrl()}nbdime/difftool?${new URLSearchParams({ base, remote })}`, '_blank');

  // dialog body: a <select> and/or a comment; returns null when cancelled
  const ask = async (title: string, ok: string, note: string, choices?: [string, string][], selected?: string) => {
    const body = el('div', '', 'min-width:28em;max-width:36em');
    const select = el('select');
    if (choices) {
      select.className = 'jp-mod-styled';
      select.style.cssText = 'display:block;width:100%;margin-bottom:12px';
      for (const [value, label] of choices) {
        select.append(Object.assign(el('option', label), { value, selected: value === selected }));
      }
      body.append(select);
    }
    const text = el('textarea', '', 'display:block;width:100%;box-sizing:border-box;min-height:6em');
    text.className = 'jp-mod-styled';
    text.placeholder = note;
    body.append(text);
    const res = await showDialog({
      title,
      body: new Widget({ node: body }),
      focusNodeSelector: choices ? 'select' : 'textarea',
      buttons: [Dialog.cancelButton({ label: 'Zrušit' }), Dialog.okButton({ label: ok })]
    });
    return res.button.accept ? { value: select.value, komentar: text.value } : null;
  };

  app.commands.addCommand('nbcheck:submit', {
    label: 'Odevzdat…',
    caption: 'Odevzdá otevřený notebook učitelům třídy (verze se archivují, učitelům přijde e-mail)',
    isEnabled: () => current() !== null,
    execute: async () => {
      const panel = current();
      if (!panel?.model) {
        return;
      }
      try {
        const tridy = ((await api('tridy')) as Trida[]).filter(t => t.role === 'student');
        if (!tridy.length) {
          return showErrorMessage('Odevzdat', 'Nejste zapsaní v žádné třídě, do které se odevzdává. Napište vyučujícímu.');
        }
        const m = metaOf(panel.model.getMetadata('odevzdani'));
        const choices = tridy.flatMap(t => t.ukoly.map(u => [JSON.stringify([t.id, u]), `${t.nazev} – ${u}`] as [string, string]));
        const res = await ask('Odevzdat notebook', 'Odevzdat', 'Poznámka pro učitele (nepovinná)', choices, JSON.stringify([m.trida, m.ukol]));
        if (!res) {
          return;
        }
        const [trida, ukol] = JSON.parse(res.value);
        panel.model.setMetadata('odevzdani', { trida, ukol });
        const notebook = clean(panel.model.toJSON()); // current state, including unsaved changes
        const z: Zaznam = await api('akce', {}, { trida, ukol, akce: 'odevzdat', notebook, komentar: res.komentar });
        await panel.context.save();
        if (panel.context.path.startsWith('odevzdani/')) {
          panel.dispose(); // a returned version: no edits until the teacher returns it again
        }
        Notification.success(`Odevzdáno (${ukol}, verze ${z.n}). Učitelům i vám přišel e-mail.`, { autoClose: 6000 });
      } catch (err) {
        await showErrorMessage('Odevzdání se nepovedlo', (err as Error).message);
      }
    }
  });

  app.commands.addCommand('nbcheck:comment', {
    label: 'Vložit komentář učitele',
    caption: 'Pod aktivní buňku vloží markdown buňku s komentářem (jen ve verzi otevřené k hodnocení)',
    isVisible: teacher,
    isEnabled: reviewed,
    execute: () => {
      const panel = current();
      if (!panel) {
        return;
      }
      NotebookActions.insertBelow(panel.content);
      NotebookActions.changeCellType(panel.content, 'markdown');
      const cell = panel.content.activeCell!;
      // alert-warning: a yellow box styled by JupyterLab itself (also in nbdime and on verejne.py pages);
      // blank lines around the text, else Markdown inside the HTML block is not rendered
      const prefix = `💬 **${user}:** `;
      cell.model.sharedModel.setSource(`<div class="alert alert-warning">\n\n${prefix}\n\n</div>`);
      cell.model.setMetadata('odevzdani', { komentar: user }); // locked for the student, see lock()
      panel.content.mode = 'edit';
      // after the editor of the new markdown cell exists, else the cursor stays before the text
      void cell.ready.then(() => requestAnimationFrame(() => {
        cell.editor?.setCursorPosition({ line: 2, column: prefix.length });
        cell.editor?.focus();
      }));
    }
  });

  const review = async (akce: 'vratit' | 'uznat') => {
    const panel = current();
    const m = metaOf(panel?.model?.getMetadata('odevzdani'));
    if (!panel?.model || !m.student) {
      return;
    }
    const vratit = akce === 'vratit';
    const res = await ask(
      `${vratit ? 'Vrátit k přepracování' : 'Uznat jako splněné'}: ${m.student}, ${m.ukol}`,
      vratit ? 'Vrátit' : 'Uznat',
      'Celkový komentář pro studenta (přijde i e-mailem, nepovinný)'
    );
    if (!res) {
      return;
    }
    try {
      await panel.context.save();
      const z: Zaznam = await api('akce', {}, { trida: m.trida, ukol: m.ukol, student: m.student, akce, notebook: clean(panel.model.toJSON()), komentar: res.komentar });
      panel.dispose(); // handled: no edits until the student submits again
      Notification.success(`${STAV[z.akce]} (verze ${z.n}), studentovi přišel e-mail.`, { autoClose: 6000 });
    } catch (err) {
      await showErrorMessage('Akce se nepovedla', (err as Error).message);
    }
  };
  app.commands.addCommand('nbcheck:return', {
    label: 'Vrátit k přepracování…',
    caption: 'Vrátí studentovi otevřený notebook s komentáři (jen odevzdaná verze otevřená z panelu Odevzdání)',
    isVisible: teacher,
    isEnabled: reviewed,
    execute: () => review('vratit')
  });
  app.commands.addCommand('nbcheck:accept', {
    label: 'Uznat jako splněné…',
    caption: 'Uzná úkol, studentovi pošle otevřený notebook s komentáři',
    isVisible: teacher,
    isEnabled: reviewed,
    execute: () => review('uznat')
  });

  // Panel: student = my tasks, teacher = students × tasks; click -> versions with open / compare / review.
  app.commands.addCommand('nbcheck:submissions', {
    label: 'Odevzdání',
    caption: 'Přehled odevzdaných notebooků, všech verzí a komentářů',
    execute: () => {
      const content = new Widget();
      content.node.style.cssText = 'padding:16px;overflow:auto';
      const widget = new MainAreaWidget({ content });
      widget.title.label = 'Odevzdání';
      widget.title.closable = true;
      const badge = (akce: Akce, text = STAV[akce]) =>
        el('span', text, `background:${BARVA[akce]};color:#212529;padding:1px 8px;border-radius:8px;white-space:nowrap`);
      const table = (head: string[]) => {
        const t = el('table', '', 'border-collapse:collapse;margin-bottom:24px');
        const tr = el('tr');
        head.forEach(h => tr.append(el('th', h, CELL)));
        t.append(tr);
        return t;
      };

      const load = async () => {
        content.node.replaceChildren(el('p', 'Načítám…'));
        const tridy: Trida[] = await api('tridy');
        const nodes: HTMLElement[] = [el('p', tridy.length ? '' : 'Nejste v žádné třídě, do které se odevzdává.')];
        nodes[0].append(button('Obnovit', load));
        for (const t of tridy) {
          const p = await api('prehled', { trida: t.id });
          nodes.push(el('h2', `${t.nazev}${t.role === 'ucitel' ? ' (učitel)' : ''}`));
          // teacher: a row per student, a column per task (click a cell); student: a row per task
          const ucitel = t.role === 'ucitel';
          const tab = table(ucitel ? ['Student', ...t.ukoly] : ['Úkol', 'Stav', '']);
          for (const s of p.studenti as string[]) {
            for (const ukoly of ucitel ? [t.ukoly] : t.ukoly.map(u => [u])) {
              const tr = el('tr');
              tr.append(el('td', ucitel ? s : ukoly[0], CELL));
              for (const u of ukoly) {
                const stav: { stav: Akce; verze: number } | undefined = p.stav[s]?.[u];
                const td = el('td', '', CELL);
                td.append(stav ? badge(stav.stav, `${STAV[stav.stav]} (${stav.verze})`) : el('span', '–', 'color:var(--jp-ui-font-color3)'));
                tr.append(td);
                if (stav && ucitel) {
                  td.style.cursor = 'pointer';
                  td.title = 'Verze a komentáře';
                  td.onclick = () => detail(t, u, s).catch(err => showErrorMessage('Chyba', err.message));
                } else if (stav) {
                  tr.append(el('td', '', CELL));
                  tr.lastElementChild!.append(button('Verze a komentáře', () => detail(t, u, s)));
                }
              }
              tab.append(tr);
            }
          }
          nodes.push(tab);
        }
        content.node.replaceChildren(...nodes);
      };

      const detail = async (t: Trida, ukol: string, student: string) => {
        const verze: Zaznam[] = await api('verze', { trida: t.id, ukol, student });
        const last = verze[verze.length - 1];
        const head = el('p');
        head.append(button('← Zpět', load), button('Obnovit', () => detail(t, ukol, student)));
        const nodes: HTMLElement[] = [head, el('h2', `${t.nazev} – ${ukol}${t.role === 'ucitel' ? ` – ${student}` : ''}`)];
        if (t.role === 'ucitel' && last?.akce === 'odevzdano') {
          const p = el('p', 'Otevřete poslední verzi, vložte komentáře (MENDELU → Vložit komentář učitele) a v notebooku zvolte MENDELU → Vrátit k přepracování… nebo Uznat jako splněné….');
          p.append(
            el('br'),
            button('Otevřít k hodnocení', async () => open(await download(t, ukol, student, last))),
            button('Uznat bez komentářů', async () => {
              const res = await ask(`Uznat jako splněné: ${student}, ${ukol}`, 'Uznat', 'Celkový komentář (nepovinný)');
              if (res) {
                await api('akce', {}, { trida: t.id, ukol, student, akce: 'uznat', komentar: res.komentar });
                await detail(t, ukol, student);
              }
            })
          );
          nodes.push(p);
        }
        // open only on your turn (teacher: submitted, student: returned) or when accepted; nbdime diffs always
        const ucitel = t.role === 'ucitel';
        const naTahu = last?.akce === 'splneno' || last?.akce === (ucitel ? 'odevzdano' : 'vraceno');
        if (!naTahu) {
          nodes.push(el('p', ucitel ? 'Vráceno studentovi. Otevřít půjde, až ho znovu odevzdá.'
            : 'Odevzdáno, čeká na učitele. Otevřít a upravit půjde, až ho učitel vrátí.', 'color:var(--jp-ui-font-color2)'));
        }
        const tab = table(['Verze', 'Stav', 'Kdo', 'Kdy', 'Komentář', '']);
        verze.forEach((z, i) => {
          const tr = el('tr');
          tr.append(el('td', String(z.n), CELL));
          tr.append(el('td', '', CELL));
          tr.lastElementChild!.append(badge(z.akce));
          for (const text of [z.kdo, z.cas]) {
            tr.append(el('td', text, CELL + ';white-space:nowrap'));
          }
          tr.append(el('td', z.komentar, CELL + ';white-space:pre-wrap;max-width:30em'));
          const actions = el('td', '', CELL + ';white-space:nowrap');
          const prev = verze.slice(0, i).reverse().find(v => v.soubor);
          if (z.soubor && naTahu) {
            actions.append(button('Otevřít', async () => open(await download(t, ukol, student, z))));
          }
          if (z.soubor && prev) {
            actions.append(button('Porovnat s předchozí', async () =>
              diff(await download(t, ukol, student, prev, true), await download(t, ukol, student, z, true))));
          }
          tr.append(actions);
          tab.append(tr);
        });
        nodes.push(tab);
        content.node.replaceChildren(...nodes);
      };

      app.shell.add(widget, 'main');
      load().catch(err => content.node.replaceChildren(el('p', `Odevzdání nejde načíst: ${err.message}`)));
    }
  });

  for (const command of ['nbcheck:submit', 'nbcheck:submissions', 'nbcheck:comment', 'nbcheck:return', 'nbcheck:accept']) {
    palette?.addItem({ command, category: 'MENDELU' });
  }
}

