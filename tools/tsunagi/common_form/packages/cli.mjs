#!/usr/bin/env node
// The command a2a-common-form: node common_form.mjs with the same arguments, nothing added.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const r = spawnSync(process.execPath, [fileURLToPath(new URL('./common_form.mjs', import.meta.url)), ...process.argv.slice(2)],
  { stdio: 'inherit' });
process.exitCode = r.status ?? 1;
