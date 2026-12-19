import { defineConfig } from '@playwright/test'

const URL = 'http://localhost:4173'

/** Runs the production build in a real browser, with the API's answers replaced by fixtures. */
export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  use: {
    baseURL: URL,
    trace: 'retain-on-failure',
    launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }, // WebGL without a GPU
  },
  webServer: {
    command: 'npm run build && npm run preview -- --port 4173 --strictPort',
    url: URL,
    reuseExistingServer: false,
  },
})
