import {defineConfig, devices} from '@playwright/test'
const demoOrigin = process.env.REKHA_DEMO_ORIGIN
export default defineConfig({
  testDir: './e2e',
  use: {baseURL: demoOrigin || 'http://127.0.0.1:8765'},
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome'],
    ...(process.env.REKHA_BROWSER_CHANNEL ? {channel: process.env.REKHA_BROWSER_CHANNEL} : {})}}],
  webServer: demoOrigin ? undefined : {command: 'python -m uvicorn backend.app.main:app --port 8765', cwd: '..',
    url: 'http://127.0.0.1:8765/', env: {REKHA_DATABASE: 'sqlite:///./rekha-e2e.sqlite'},
    reuseExistingServer: false, timeout: 30000},
})

