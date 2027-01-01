// The page index.html, opened in a real browser and asked about cards, against what common_form.mjs answers for the same
// bytes in Node. Needs Node 22 or later and Chrome or Chromium; no package is installed and nothing outside is asked.
//
//     node page_test.mjs [CARDS]        CARDS random cards, 400 when not said. CHROME names the browser when it is not found.
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { SAY, Unreadable, because, covered, findings, written } from '../common_form.mjs';

const HERE = fileURLToPath(new URL('.', import.meta.url));
const CARDS = Number(process.argv[2] ?? 400);
const page = readFileSync(join(HERE, 'index.html'), 'utf8');
const sha = (b) => createHash('sha256').update(b).digest('hex');
let ok = 0;
const wrong = [];
const t = (name, good, detail = '') => {
  if (good) ok += 1;
  else { wrong.push(name); console.log(`NG ${name} ${String(detail).slice(0, 400)}`); }
};
const same = (name, a, b) => t(name, JSON.stringify(a) === JSON.stringify(b), `${JSON.stringify(a)} / ${JSON.stringify(b)}`);

// ---- the file itself
const program = readFileSync(join(HERE, '..', 'common_form.mjs'), 'utf8');
t('index.html is what this checkout builds', spawnSync(process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3'), ['-I', join(HERE, 'build.py'), '--check']).status === 0);
t('the program is in the page byte for byte', page.includes(`<script type="module">${program}\n// The page around`));
t('the page names the sha256 of the program', page.includes(`<code>${sha(program)}</code>`));
t('one script, one style, no element that loads', (page.match(/<script/g) ?? []).length === 1 && (page.match(/<style/g) ?? []).length === 1
  && !/<(?:link|img|iframe|object|embed|video|audio|source|base)\b|\bsrc\s*=|@import|url\(/.test(page.replace(program, '')));
for (const href of page.match(/href="[^"]*"/g)) t(`link ${href}`, /^href="https:\/\/(?:github\.com\/(?:ogasurfproject-jpg\/tsunagi|a2aproject\/A2A)|pypi\.org\/project\/a2a-common-form|www\.npmjs\.com\/package\/a2a-common-form)[/"]/.test(href));

// ---- the browser, through its own debugging protocol
const chrome = [process.env.CHROME, '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ...(process.platform === 'win32' ? [`${process.env.PROGRAMFILES}\\Google\\Chrome\\Application\\chrome.exe`,
    `${process.env['PROGRAMFILES(X86)']}\\Google\\Chrome\\Application\\chrome.exe`,
    `${process.env.LOCALAPPDATA}\\Google\\Chrome\\Application\\chrome.exe`] : [])].find((p) => p && existsSync(p));
if (!chrome) throw new Error('no Chrome or Chromium: set CHROME');
const home = mkdtempSync(join(tmpdir(), 'page-test-'));
let browser;
/** Where the browser listens. It opens this page and nothing else, so it may run without its own sandbox where the machine
 *  gives it none (as root, or where user namespaces are off). */
const start = (more) => new Promise((res, rej) => {
  let s = '';
  browser = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${home}`, '--no-first-run',
    '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', '--disable-gpu', ...more, 'about:blank'],
  { stdio: ['ignore', 'ignore', 'pipe'] });
  const late = setTimeout(() => rej(new Error(`the browser did not start: ${s.slice(-400)}`)), 60000);
  browser.stderr.on('data', (d) => {
    s += d;
    const m = /DevTools listening on (ws:\S+)/.exec(s);
    if (m) { clearTimeout(late); res(m[1]); }
  });
  browser.on('exit', (c) => { clearTimeout(late); rej(new Error(`the browser ended with ${c}: ${s.slice(-400)}`)); });
});
const wsUrl = await start([]).catch(() => start(['--no-sandbox']));
const ws = new WebSocket(wsUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let id = 0;
const waiting = new Map(), requests = [], errors = [];
ws.onmessage = ({ data }) => {
  const m = JSON.parse(data);
  if (m.id) {
    const [res, rej] = waiting.get(m.id);
    waiting.delete(m.id);
    if (m.error) rej(new Error(m.error.message)); else res(m.result);
  } else if (m.method === 'Network.requestWillBeSent') requests.push(m.params.request.url);
  else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
  else if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning', 'assert'].includes(m.params.type)) errors.push(`console: ${m.params.args.map((a) => a.value ?? a.description).join(' ')}`);
  else if (m.method === 'Log.entryAdded' && ['error', 'warning'].includes(m.params.entry.level)) errors.push(`log: ${m.params.entry.text}`);
};
let session;
const ask = (method, params = {}) => new Promise((res, rej) => {
  id += 1;
  waiting.set(id, [res, rej]);
  ws.send(JSON.stringify({ id, method, params, ...(session ? { sessionId: session } : {}) }));
});
const run = async (expression) => {
  const r = await ask('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
  return r.result.value;
};

// What the page shows, read from its elements.
const SEE = `(async () => {
  await new Promise((r) => setTimeout(r, 0));
  const $ = (i) => document.getElementById(i), s = (i) => $(i).textContent;
  for (let n = 0; n < 200 && !$('bytes').hidden && !s('sha'); n += 1) await new Promise((r) => setTimeout(r, 5));
  const list = (i) => [...$(i).children].map((li) => [...li.children].map((x) => x.textContent));
  return { verdict: s('verdict'), more: s('more'), list: list('list'), done: list('done'), say: s('write-say'), bad: document.querySelector('.say').className,
    out: $('out').hidden ? null : s('out'), bytes: $('bytes').hidden ? null : [s('jcs'), s('len'), s('sha')],
    buttons: [$('copy').disabled, $('save').disabled], odd: document.querySelectorAll('img,iframe,script:not([type=module]),object,embed,svg,form').length, hit: window.hit ?? 0 };
})()`;
const give = (text, guard, drop) => `(() => { const $ = (i) => document.getElementById(i);
  $('guard').checked = ${guard}; $('drop').checked = ${drop};
  $('card').value = ${JSON.stringify(text)}; $('card').dispatchEvent(new Event('input')); $('guard').dispatchEvent(new Event('change')); })()`;

/** What it must show for these bytes: worked out here, from the program's own answers. */
function expected(raw, guard, drop) {
  let bad, made;
  try {
    bad = findings(raw, guard);
    made = written(raw, drop);
  } catch (e) {
    if (!(e instanceof Unreadable)) throw e;
    return { unreadable: e.message };
  }
  const [out, done, left] = made;
  const common = findings(raw).length === 0;
  const cover = out !== null ? covered(new TextEncoder().encode(out)) : common ? covered(raw) : null;
  return { n: bad.length, list: bad.slice(0, 200).map(([p, w]) => [p || '/', because(p, w)]), out,
    done: (out !== null ? done : common ? [] : left).slice(0, 200).map(([p, w, what]) => [p || '/', what ? what + (w === 'signatures' ? `; ${SAY[w]}` : '') : because(p, w)]),
    bytes: cover && [new TextDecoder().decode(cover), `${cover.length} bytes`, sha(cover)] };
}
function compare(name, seen, want) {
  if (want.unreadable !== undefined) {
    same(name, [seen.verdict, seen.more.toLowerCase(), seen.list, seen.done, seen.out, seen.bytes, seen.buttons], ['Not readable', `${want.unreadable}.`.toLowerCase(), [], [], null, null, [true, true]]);
    return;
  }
  const cut = (rows) => rows.filter((r) => r.length === 2);
  same(name, [seen.verdict, cut(seen.list), cut(seen.done), seen.out, seen.bytes, seen.buttons, seen.odd, seen.hit],
    [want.n === 0 ? 'Common form' : want.n === 1 ? '1 place' : `${want.n} places`, want.list, want.done, want.out, want.bytes, [want.out === null, want.out === null], 0, 0]);
}

try {
  const { targetId } = await ask('Target.createTarget', { url: 'about:blank' });
  session = (await ask('Target.attachToTarget', { targetId, flatten: true })).sessionId;
  for (const d of ['Page', 'Runtime', 'Network', 'DOM', 'Log']) await ask(`${d}.enable`);
  const url = pathToFileURL(join(HERE, 'index.html')).href;
  await ask('Page.navigate', { url });
  for (let n = 0; n < 200 && !(await run("document.readyState === 'complete' && !!document.getElementById('verdict')?.textContent")); n += 1) await new Promise((r) => setTimeout(r, 50));
  const example = await run("document.getElementById('card').value");
  compare('the example it opens with', await run(SEE), expected(Buffer.from(example), false, false));

  // ---- random cards: the example changed in one to four places, some broken as text, some with names that are markup
  let seed = Number(process.env.SEED ?? 20261224);
  const rnd = (n) => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return Math.floor((seed / 4294967296) * n); };
  const pick = (a) => a[rnd(a.length)];
  const NAMES = ['url', 'security', 'x-note', '<img src=x onerror="window.hit=1">', '__proto__', '', 'a/b~c', 'constructor', '見積', '</textarea><script>window.hit=1</script>', 'toString', '\u2028'];
  const VALUES = [null, '', [], {}, false, true, 0, 9007199254740993, 1.5, 'x', '<b>x</b><script>window.hit=1</script>', ['a'], { a: [] }, '日本語 \u2028 \u0085', [[]], { streaming: true }];
  const change = (o) => {
    const inner = Object.values(o).filter((x) => x && typeof x === 'object');
    if (inner.length && rnd(3)) return change(pick(inner));
    const keys = Object.keys(o);
    const k = rnd(5) || !keys.length ? pick([...keys, pick(NAMES)]) : pick(keys);
    if (Array.isArray(o)) { if (rnd(2)) o.push(structuredClone(pick(VALUES))); else o.pop(); return undefined; }
    if (rnd(4) === 0) delete o[k];
    else Object.defineProperty(o, k, { value: structuredClone(pick(VALUES)), enumerable: true, configurable: true, writable: true });
    return undefined;
  };
  const entry = { protected: Buffer.from('{"alg":"ES256","kid":"k","typ":"JOSE"}').toString('base64url'), signature: 'A'.repeat(86) };
  const kinds = { common: 0, not: 0, unreadable: 0, written: 0 };
  for (let n = 0; n < CARDS; n += 1) {
    const card = JSON.parse(example);
    if (n % 3 === 0) { delete card.url; delete card.documentationUrl; card.capabilities = { streaming: true }; delete card.skills[0].examples; }
    if (n % 3 !== 0 || n % 2) for (let m = rnd(4) + (n % 3 ? 1 : 0); m > 0; m -= 1) change(card);
    if (rnd(3) === 0) card.signatures = pick([[entry], [entry, entry], [], [{ ...entry, header: {} }], 'x']);
    let text = JSON.stringify(card, null, pick([0, 2, '\t']));
    if (n % 11 === 5) { const i = rnd(text.length); text = pick([text.slice(0, i), text.slice(0, i) + pick(['"', '}', ',', '\\', '\u0000', '1']) + text.slice(i), `${text} x`]); }
    if (n % 13 === 6) text = text.replace('"version"', '"version": "9", "version"');
    const guard = !!rnd(2), drop = !!rnd(2);
    const want = expected(Buffer.from(text), guard, drop);
    kinds[want.unreadable !== undefined ? 'unreadable' : want.n ? 'not' : 'common'] += 1;
    if (want.out) kinds.written += 1;
    await run(give(text, guard, drop));
    compare(`card ${n}`, await run(SEE), want);
    // each place, chosen: what is selected in the text is that member, or the object an absent member is missing from
    if (n % 8 === 1 && want.n && want.unreadable === undefined) {
      const picked = await run(`[...document.querySelectorAll('#list button')].slice(0, 12).map((b) => { b.click(); const c = document.getElementById('card'); return [b.textContent, c.value.slice(c.selectionStart, c.selectionEnd)]; })`);
      const absent = new Set(findings(Buffer.from(text), guard).filter(([, w]) => w === 'absent' || w === 'unsigned').map(([p]) => p));
      for (const [path, cut] of picked) {
        const last = path.slice(path.lastIndexOf('/') + 1).replaceAll('~1', '/').replaceAll('~0', '~');
        const named = cut.startsWith('"') && cut.slice(JSON.stringify(last).length).trimStart().startsWith(':');
        t(`card ${n}: ${path} chosen`, path === '/' || absent.has(path) || /^\d+$/.test(last) || (named && cut.startsWith(JSON.stringify(last))), cut.slice(0, 120));
        const whole = [cut, `{${cut}}`].some((x) => { try { JSON.parse(x); return true; } catch { return false; } });
        t(`card ${n}: ${path} chosen, one whole value or member`, whole, cut.slice(0, 120));
      }
    }
  }
  t('all four kinds of card were met', Object.values(kinds).every((x) => x > CARDS / 40), JSON.stringify(kinds));

  // ---- files, as they are
  const files = { 'not UTF-8': Buffer.concat([Buffer.from(example.slice(0, 20)), Buffer.from([0xff]), Buffer.from(example.slice(20))]),
    'a byte order mark': Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from(example)]), 'CR LF': Buffer.from(example.replaceAll('\n', '\r\n')),
    empty: Buffer.from(' '), 'one byte too many': Buffer.alloc((1 << 20) + 1, 32),
    'nested past reading': Buffer.from(`{"a":${'['.repeat(600)}${']'.repeat(600)}}`),
    'in common form, and too large once written': Buffer.from(example.replace('"url": "https://agent.example.com/a2a",\n  "supported', '"supported').replace('"documentationUrl": "",\n', '')
      .replace('"capabilities": {}', `"capabilities": {"extensions": [{"uri": "u", "params": {"n": [${'1e15,'.repeat(199999)}1]}}]}`).replace(',\n      "examples": []', '')),
    'a megabyte': Buffer.from(JSON.stringify({ ...JSON.parse(example), skills: Array.from({ length: 5300 }, (_, i) => ({ id: `s${i}`, name: 'n', description: 'd'.repeat(110), tags: ['t'], examples: [] })) })) };
  const { root } = await ask('DOM.getDocument');
  const { nodeId } = await ask('DOM.querySelector', { nodeId: root.nodeId, selector: '#file' });
  await run("document.getElementById('guard').checked = false; document.getElementById('drop').checked = true");
  for (const [name, bytes] of Object.entries(files)) {
    const f = join(home, `${name}.json`);
    writeFileSync(f, bytes);
    const before = Date.now();
    await ask('DOM.setFileInputFiles', { files: [f], nodeId });
    for (let n = 0; n < 400 && !(await run("document.getElementById('what').textContent")).startsWith(`${name}.json`); n += 1) await new Promise((r) => setTimeout(r, 25));
    compare(`file: ${name}`, await run(SEE), expected(bytes, false, true));
    t(`file: ${name}: answered within 10 seconds`, Date.now() - before < 10000, Date.now() - before);
  }
  await run("document.getElementById('clear').click()");
  same('cleared', await run("[document.getElementById('verdict').textContent, document.getElementById('out').hidden, document.getElementById('list').children.length]"), ['No card yet', true, 0]);

  // ---- what a browser that translates the page may not touch: every element that shows a text of the card's
  await run(give(example.replace('"documentationUrl": ""', '"見積": 1'), false, true));
  await run(SEE);
  same('no text of the card is open to translation', await run(`[...document.querySelectorAll('body *')].filter((e) => [...e.childNodes].some((c) => c.nodeType === 3
    && /見積|Example booking|agent\\.example|[0-9a-f]{64}/.test(c.data)) && e.closest('[translate="no"]') === null && e.tagName !== 'SCRIPT' && e.tagName !== 'CODE').map((e) => e.outerHTML.slice(0, 80))`), []);
  same('errors, warnings and refusals in the page so far', errors, []);

  // ---- nothing leaves, and nothing else runs
  same('requests made: the page itself', requests, [url]);
  const blocked = await run(`(async () => { const seen = []; addEventListener('securitypolicyviolation', (e) => seen.push(e.effectiveDirective));
    const out = [await fetch('https://example.com/').then(() => 'sent', () => 'refused')];
    out.push((() => { try { return navigator.sendBeacon('https://example.com/', 'x') ? 'queued' : 'refused'; } catch { return 'refused'; } })());
    const i = new Image(); i.src = 'https://example.com/x.png'; document.body.append(i);
    const s = document.createElement('script'); s.textContent = 'window.hit = 9'; document.body.append(s);
    await new Promise((r) => setTimeout(r, 300)); i.remove(); s.remove(); return [out[0], [...new Set(seen)].sort(), window.hit ?? 0]; })()`);
  same('its policy refuses a request, an image and another script', blocked, ['refused', ['connect-src', 'img-src', 'script-src-elem'], 0]);
  t('no request reached the network', requests.every((u) => u === url || u.startsWith('https://example.com/')));

  // ---- served over HTTP, as it will be: one request, and the same first answer
  const served = [];
  const server = createServer((q, r) => { served.push(q.url); r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(page); });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  await ask('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/agent-card/` });
  for (let n = 0; n < 200 && !(await run("location.protocol === 'http:' && document.readyState === 'complete' && !!document.getElementById('verdict')?.textContent").catch(() => false)); n += 1) await new Promise((r) => setTimeout(r, 50));
  compare('served over HTTP', await run(SEE), expected(Buffer.from(example), false, false));
  await new Promise((r) => setTimeout(r, 500));
  same('served over HTTP: one request', served, ['/agent-card/']);
  server.closeAllConnections();
  server.close();

  // ---- it fits
  for (const width of [320, 375, 700, 821, 1000, 1280, 1920]) {
    await ask('Emulation.setDeviceMetricsOverride', { width, height: 800, deviceScaleFactor: 1, mobile: width < 700 });
    await run(give(example.replace('Example booking agent', 'x'.repeat(300)), true, true));
    await run(SEE);
    t(`no sideways scroll at ${width}`, await run('document.documentElement.scrollWidth <= innerWidth'));
  }
  same('errors in the page', errors.filter((e) => !/Content Security Policy|violates the following|example\.com/.test(e)), []);
  console.log(`cards: ${JSON.stringify(kinds)}`);
} finally {
  browser.removeAllListeners('exit');
  const gone = new Promise((r) => browser.once('exit', r));
  browser.kill();
  await gone;
  // Its helpers may still be writing there for a moment. A folder left in the temporary directory is not a wrong page.
  try { rmSync(home, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }); } catch (e) { console.log(`left behind: ${home} (${e.code})`); }
}
console.log(wrong.length ? `${wrong.length} wrong, ${ok} right` : `ALL PASS (${ok} checks)`);
process.exitCode = wrong.length ? 1 : 0;
