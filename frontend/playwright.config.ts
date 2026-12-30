import { defineConfig } from '@playwright/test';

const FAKES = 'http://localhost:9099';

export default defineConfig({
  testDir: 'tests/e2e',
  workers: 1,
  timeout: 40_000,
  use: { trace: 'retain-on-failure' },
  webServer: [
    {
      command: 'uv run python -m tests.fakes',
      cwd: '../backend',
      url: `${FAKES}/jwks`,
      reuseExistingServer: false,
    },
    {
      command: 'uv run uvicorn app.main:app --port 8000',
      cwd: '../backend',
      url: 'http://localhost:8000/health',
      reuseExistingServer: false,
      env: {
        ENVIRONMENT: 'local',
        PUBLIC_URL: 'http://localhost:8000',
        DATABASE_URL:
          process.env.E2E_DATABASE_URL ??
          'postgresql+asyncpg://leoex:leoex@localhost:5432/leoex_e2e',
        SESSION_SECRET: 'browser-test-secret-browser-test-secret',
        EXTENSION_ID: 'lkdpecgjceoidengjekajppjleiffbee',
        REDIS_URL: process.env.E2E_REDIS_URL ?? 'redis://localhost:6379/14',
        ANSWER_CACHE_HOURS: '0', // the tests count tokens
        GOOGLE_CLIENT_ID: 'test-client',
        GOOGLE_CLIENT_SECRET: 'test-client-secret',
        GOOGLE_DISCOVERY_URL: `${FAKES}/.well-known/openid-configuration`,
        GEMINI_API_KEYS: 'gem-a',
        MISTRAL_API_KEYS: 'mis-a',
        GEMINI_BASE_URL: FAKES,
        MISTRAL_BASE_URL: FAKES,
        OWNER_EMAILS: 'owner@example.com',
      },
    },
  ],
});
