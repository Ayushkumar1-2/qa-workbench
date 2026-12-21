import { defineConfig, devices } from '@playwright/test';

const PORT = 4321;
/** Set BASE_URL to test a deployed site instead of the local build. */
const live = process.env['BASE_URL'];
const ci = Boolean(process.env['CI']);

export default defineConfig({
  testDir: 'tests',
  timeout: 120_000,
  expect: { timeout: 20_000 },
  fullyParallel: true,
  forbidOnly: ci,
  retries: ci ? 1 : 0,
  workers: ci ? 2 : 3,
  reporter: ci
    ? [['github'], ['html', { open: 'never' }], ['junit', { outputFile: 'test-results/junit.xml' }]]
    : 'list',
  use: {
    baseURL: live ?? `http://127.0.0.1:${PORT}/qa-workbench/`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  ...(!live && {
    webServer: {
      command: `node ../../scripts/serve.mjs ${PORT}`,
      url: `http://127.0.0.1:${PORT}/qa-workbench/`,
      reuseExistingServer: false,
    },
  }),
});
