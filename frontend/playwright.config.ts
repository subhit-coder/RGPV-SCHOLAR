import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:5173'
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'
export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  workers: 1,
  reporter: 'list',
  use: {
    baseURL,
    browserName: 'chromium',
    channel: process.platform === 'win32' ? 'chrome' : undefined,
    colorScheme: 'light',
    reducedMotion: 'reduce',
    screenshot: 'only-on-failure',
    viewport: { width: 1366, height: 768 },
  },
  webServer: [
    { command: 'npm run dev', url: baseURL, reuseExistingServer: true },
    {
      command: `${python} -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8000/health/live',
      reuseExistingServer: true,
    },
  ],
})
