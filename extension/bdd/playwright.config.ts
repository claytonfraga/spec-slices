import { defineConfig } from '@playwright/test'
import { defineBddConfig } from 'playwright-bdd'

const testDir = defineBddConfig({
  featuresRoot: '../specs',
  features: '../specs/**/*.feature',
  steps: './steps/**/*.ts',
  missingSteps: 'fail-on-gen',
})

export default defineConfig({
  testDir,
  forbidOnly: true,
  workers: 1,
  timeout: 120000,
  use: { baseURL: process.env.BDD_BASE_URL, actionTimeout: 15000 },
  projects: (['chromium', 'firefox'] as const).map(browserName => ({
    name: browserName, use: { browserName },
  })),
  reporter: [['list'], ['html', { open: 'never' }], ['json', { outputFile: 'results.json' }]],
})
