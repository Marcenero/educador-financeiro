import { defineConfig } from '@playwright/test';

export default defineConfig({
    testDir: './tests',
    workers: 1,
    use: {
        baseURL: 'http://127.0.0.1:3000',
        channel: process.env.FINGUIA_BROWSER_CHANNEL,
        trace: 'retain-on-failure',
    },
    webServer: {
        command: process.env.FINGUIA_PRODUCTION_TEST === '1' ? 'npm run start' : 'npm run dev',
        url: 'http://127.0.0.1:3000',
        reuseExistingServer: !process.env.CI,
        timeout: 90000,
    },
});
