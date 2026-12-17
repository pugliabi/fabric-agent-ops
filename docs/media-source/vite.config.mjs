// The real app from app/src, with client.ts here in place of the one that talks to Fabric.
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const app = fileURLToPath(new URL('../../app', import.meta.url));
const react = createRequire(`${app}/package.json`)('@vitejs/plugin-react-swc');
const demo = fileURLToPath(new URL('./client.ts', import.meta.url));

export default {
  root: app,
  cacheDir: `${app}/node_modules/.vite-demo`,
  server: { port: 5198, strictPort: true, fs: { allow: [fileURLToPath(new URL('../..', import.meta.url))] } },
  plugins: [
    { name: 'sample-data', enforce: 'pre', resolveId: (id, from) => (id === './client' && from?.replace(/\\/g, '/').includes('/app/src/') ? demo : null) },
    (react.default ?? react)(),
  ],
};
