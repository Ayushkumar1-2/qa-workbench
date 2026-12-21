import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://ayushkumar1-2.github.io',
  base: '/qa-workbench/',
  trailingSlash: 'always',
  // The CSP allows no inline scripts or styles, so everything is written to files.
  build: { inlineStylesheets: 'never' },
  vite: {
    build: { assetsInlineLimit: 0 },
    worker: { format: 'es' },
  },
  devToolbar: { enabled: false },
});
