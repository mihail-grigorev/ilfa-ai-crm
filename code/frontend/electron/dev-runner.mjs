import { spawn } from 'node:child_process';
import http from 'node:http';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const electronPath = require('electron');

function waitForUrl(url, retries = 40) {
  return new Promise((resolve, reject) => {
    const attempt = (left) => {
      const req = http.get(url, (res) => {
        res.resume();
        resolve();
      });
      req.on('error', () => {
        if (left <= 0) reject(new Error(`Timeout waiting for ${url}`));
        else setTimeout(() => attempt(left - 1), 500);
      });
    };
    attempt(retries);
  });
}

const isWin = process.platform === 'win32';
const npmCmd = isWin ? 'npm.cmd' : 'npm';

const compile = spawn(npmCmd, ['run', 'electron:compile'], { stdio: 'inherit', shell: isWin });
compile.on('exit', async (code) => {
  if (code !== 0) process.exit(code || 1);
  const vite = spawn(npmCmd, ['run', 'dev'], { stdio: 'inherit', shell: isWin });
  await waitForUrl('http://localhost:5173');
  const cleanEnv = { ...process.env, VITE_DEV_SERVER_URL: 'http://localhost:5173' };
  delete cleanEnv.ELECTRON_RUN_AS_NODE;
  const el = spawn(electronPath, ['.'], {
    stdio: 'inherit',
    env: cleanEnv,
  });
  el.on('exit', (elCode) => {
    vite.kill();
    process.exit(elCode ?? 0);
  });
});
