// Light / dark / follow-the-device. Loaded in <head> WITHOUT defer so the right theme is on <html> before the
// first paint (otherwise dark-mode people get a white flash on every page).
//
// The choice lives in localStorage ('light' | 'dark' | 'system'); nothing is stored on the server.
// Buttons opt in with markup only:  data-theme-set="light|dark|system"  or  data-theme-toggle (flips light <-> dark).
(function () {
  const KEY = 'fitsensai-theme';
  const THEME_COLORS = { light: '#f5f3ff', dark: '#2e1065' };  // the browser/phone toolbar: brand-50 / brand-950
  const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
  const root = document.documentElement;

  function saved() {
    try { return localStorage.getItem(KEY) || 'system'; } catch (e) { return 'system'; }
  }
  function isDark(choice) {
    return choice === 'dark' || (choice === 'system' && darkQuery.matches);
  }

  function apply(choice) {
    const dark = isDark(choice);
    root.classList.toggle('dark', dark);
    root.dataset.theme = choice;
    const meta = document.querySelector('meta[name="theme-color"]:not([data-fixed])');
    if (meta) meta.content = THEME_COLORS[dark ? 'dark' : 'light'];
    document.querySelectorAll('[data-theme-set]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.themeSet === choice));
    });
    document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
      button.setAttribute('aria-pressed', String(dark));
    });
  }

  function choose(choice) {
    try { localStorage.setItem(KEY, choice); } catch (e) { /* private mode: works until the page closes */ }
    apply(choice);
  }

  apply(saved());  // runs now, in <head>: the <body> doesn't exist yet, so this only sets the class

  document.addEventListener('DOMContentLoaded', () => apply(saved()));  // now the buttons exist: mark the active one
  darkQuery.addEventListener('change', () => { if (saved() === 'system') apply('system'); });

  document.addEventListener('click', (event) => {
    const setter = event.target.closest('[data-theme-set]');
    if (setter) return choose(setter.dataset.themeSet);
    if (event.target.closest('[data-theme-toggle]')) choose(root.classList.contains('dark') ? 'light' : 'dark');
  });
})();
