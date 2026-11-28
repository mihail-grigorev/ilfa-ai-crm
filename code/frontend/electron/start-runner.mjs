import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const electronPath = require('electron');

const cleanEnv = { ...process.env };
delete cleanEnv.ELECTRON_RUN_AS_NODE;

const el = spawn(electronPath, ['.'], {
  stdio: 'inherit',
  env: cleanEnv,
});
el.on('exit', (code) => process.exit(code ?? 0));
