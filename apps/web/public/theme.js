// Runs before the first paint, as an external file because the CSP allows no inline scripts.
(() => {
  const KEY = 'qa-workbench-theme';
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const saved = () => {
    try {
      return localStorage.getItem(KEY);
    } catch {
      return null;
    }
  };
  const apply = (dark) => {
    root.dataset.theme = dark ? 'dark' : 'light';
    document.querySelector('.theme')?.setAttribute('aria-pressed', String(dark));
  };
  const refresh = () => apply(saved() ? saved() === 'dark' : system.matches);

  root.classList.add('js');
  refresh();
  system.addEventListener('change', refresh);
  addEventListener('storage', refresh);
  addEventListener('qa-workbench-data-deleted', refresh);
  document.addEventListener('DOMContentLoaded', () => {
    refresh();
    document.querySelector('.theme')?.addEventListener('click', () => {
      const dark = root.dataset.theme !== 'dark';
      apply(dark);
      try {
        localStorage.setItem(KEY, dark ? 'dark' : 'light');
      } catch {
        // Storage is blocked, so the choice lasts for this page only.
      }
    });
  });
})();
