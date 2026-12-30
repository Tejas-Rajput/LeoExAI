import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'wxt';

// The public half of a key pair. It gives the extension the same ID on every computer, which
// Google sign-in needs. It is not a secret: every installed extension contains it.
const EXTENSION_KEY =
  'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAuDDBnTFBeaD7zLkGlcvfGiz+PLmUNSD/o35qSGCheUXKz/WtwKqLXoUUKAOhpUKBQzHrmU6LqUwu1O9fja1ZogwFlsO6f1qDt2VWo+eJCqj1FAVX8qDupNBMKbeo1OQDJ9V51nhrCEPoJLLN2Khz7lebVoMxqkEsSzZRMEyiGDrOrblzqCeDBR4RT8cC14LTrsQUJOpy2WLZiFOGuxrOKLvbGPB4v1oLUp6j2jutI2A36lfJjEwHf3+D6cYfIZSggvN7QXuR8naLJ7RH3AnguTUY4UTeR8pAvo22iWLxpTEvivXPjWCFbZz4w5nSRvuEikiLbKr6An/RoXCbSwpJIQIDAQAB';

export default defineConfig({
  srcDir: 'src',
  modules: ['@wxt-dev/module-react'],
  vite: () => ({ plugins: [tailwindcss()] }),
  webExt: { disabled: true },
  manifest: {
    name: 'LeoExAI',
    description: 'Summarize the page you are on and ask questions about it.',
    key: EXTENSION_KEY,
    minimum_chrome_version: '125',
    permissions: ['activeTab', 'identity', 'scripting', 'sidePanel', 'storage', 'tabs'],
    // Asked for one site at a time, when the user first uses LeoExAI there.
    optional_host_permissions: ['https://*/*', 'http://*/*'],
    action: { default_title: 'Open LeoExAI' },
  },
});
