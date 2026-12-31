import { defineConfig } from '@playwright/test'
import process from 'node:process'

export default defineConfig({
  testDir: './tests',
  use: {
    baseURL: process.env.DOCUMIND_BROWSER_URL || 'http://127.0.0.1:5173',
    channel: 'msedge',
  },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1366, height: 820 } } },
    { name: 'tablet', use: { viewport: { width: 820, height: 1024 } } },
    { name: 'mobile', use: { viewport: { width: 375, height: 812 } } },
  ],
})
