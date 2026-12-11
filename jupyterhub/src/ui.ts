import { showErrorMessage } from '@jupyterlab/apputils';

// Small DOM helpers for the panels (Moje sdílené notebooky, Odevzdání).
export const el = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', css = '') => {
  const e = document.createElement(tag);
  e.textContent = text;
  e.style.cssText = css;
  return e;
};

export const button = (label: string, onclick: () => unknown, warn = false) => {
  const b = el('button', label);
  b.className = `jp-Button jp-mod-styled ${warn ? 'jp-mod-warn' : 'jp-mod-reject'}`;
  b.style.margin = '2px';
  b.onclick = async () => {
    try {
      await onclick();
    } catch (err) {
      await showErrorMessage('Chyba', err instanceof Error ? err.message : String(err));
    }
  };
  return b;
};
