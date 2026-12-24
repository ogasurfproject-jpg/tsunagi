// Is this A2A 1.0 Agent Card written so that every reading of section 8.4.1 gives the same signed bytes?
// The same check as common_form.py beside it, with the same answers; that file says what common form is and what it does
// not say. No dependency and no network: findings(), covered() and written() run in Node 20 or later and in a browser, on
// the card's bytes as received (a Uint8Array).
//
//     node common_form.mjs [--guard | --bytes] CARD.json     exit 0: common form; 1: not, with every reason; 2: unreadable
//     node common_form.mjs --write [--drop-undefined] CARD.json     the card written in common form, to be signed

// From the specification's a2a.proto (a2aproject/A2A bdd9c9e). "!" REQUIRED; "?" optional, so presence can be seen;
// [T] a list; {T} a map from names to T; Struct any JSON object.
export const SCHEMA = {
"AgentCard": {"name": "string!", "description": "string!", "supportedInterfaces": "[AgentInterface]!",
  "provider": "AgentProvider", "version": "string!", "documentationUrl": "string?", "capabilities": "AgentCapabilities!",
  "securitySchemes": "{SecurityScheme}", "securityRequirements": "[SecurityRequirement]", "defaultInputModes": "[string]!",
  "defaultOutputModes": "[string]!", "skills": "[AgentSkill]!", "iconUrl": "string?"},
"AgentInterface": {"url": "string!", "protocolBinding": "string!", "tenant": "string", "protocolVersion": "string!"},
"AgentProvider": {"url": "string!", "organization": "string!"},
"AgentCapabilities": {"streaming": "bool?", "pushNotifications": "bool?", "extensions": "[AgentExtension]",
  "extendedAgentCard": "bool?"},
"AgentExtension": {"uri": "string", "description": "string", "required": "bool", "params": "Struct"},
"AgentSkill": {"id": "string!", "name": "string!", "description": "string!", "tags": "[string]!", "examples": "[string]",
  "inputModes": "[string]", "outputModes": "[string]", "securityRequirements": "[SecurityRequirement]"},
"SecurityRequirement": {"schemes": "{StringList}"},
"StringList": {"list": "[string]"},
"SecurityScheme": {"apiKeySecurityScheme": "APIKeySecurityScheme", "httpAuthSecurityScheme": "HTTPAuthSecurityScheme",
  "oauth2SecurityScheme": "OAuth2SecurityScheme", "openIdConnectSecurityScheme": "OpenIdConnectSecurityScheme",
  "mtlsSecurityScheme": "MutualTlsSecurityScheme"},
"APIKeySecurityScheme": {"description": "string", "location": "string!", "name": "string!"},
"HTTPAuthSecurityScheme": {"description": "string", "scheme": "string!", "bearerFormat": "string"},
"OAuth2SecurityScheme": {"description": "string", "flows": "OAuthFlows!", "oauth2MetadataUrl": "string"},
"OpenIdConnectSecurityScheme": {"description": "string", "openIdConnectUrl": "string!"},
"MutualTlsSecurityScheme": {"description": "string"},
"OAuthFlows": {"authorizationCode": "AuthorizationCodeOAuthFlow", "clientCredentials": "ClientCredentialsOAuthFlow",
  "implicit": "ImplicitOAuthFlow", "password": "PasswordOAuthFlow", "deviceCode": "DeviceCodeOAuthFlow"},
"AuthorizationCodeOAuthFlow": {"authorizationUrl": "string!", "tokenUrl": "string!", "refreshUrl": "string",
  "scopes": "{string}!", "pkceRequired": "bool"},
"ClientCredentialsOAuthFlow": {"tokenUrl": "string!", "refreshUrl": "string", "scopes": "{string}!"},
"ImplicitOAuthFlow": {"authorizationUrl": "string", "refreshUrl": "string", "scopes": "{string}"},
"PasswordOAuthFlow": {"tokenUrl": "string", "refreshUrl": "string", "scopes": "{string}"},
"DeviceCodeOAuthFlow": {"deviceAuthorizationUrl": "string!", "tokenUrl": "string!", "refreshUrl": "string",
  "scopes": "{string}!"}
};
const ONE_OF = ['SecurityScheme', 'OAuthFlows'];
const MAX_DEPTH = 32;
const MAX_BYTES = 1 << 20;

export const SAY = {
  "undefined": "A2A 1.0 does not define this member here",
  "empty": "an empty value: leave the member out, or give it a value",
  "default": "false is what the field means when it is absent: leave the member out",
  "absent": "a REQUIRED field is absent",
  "type": "not the type the specification gives this field",
  "one-of": "exactly one member may be set here",
  "duplicate": "the same name twice in one object",
  "text": "text that is not valid Unicode",
  "name": "a name that not every JSON reader keeps as an ordinary member",
  "number": "a whole number past 2^53 - 1, or not finite: JSON readers do not agree on it",
  "depth": "nested more than 32 deep",
  "size": "more than 1048576 bytes once written, and no card larger than that is read",
  "signature": "a signature entry is {protected, signature}, and its protected header holds alg ES256, kid and typ, and neither crit nor b64",
  "unsigned": "the card carries no signature",
  "signatures": "they cover other bytes: sign the card again"
};

export class Unreadable extends Error {}

// An object keeps its members in the order written, so a name written twice is seen.
class Pairs extends Array {}

const TOKEN = /[ \t\n\r]*(?:([{}[\],:])|("(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*")|(-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)|(true|false|null))/y;
const PARSE_DEPTH = 512;   // past this a card is not read at all

/** The card's bytes as nested Pairs, arrays and scalars. Throws Unreadable. */
export function read(raw) {
  if (raw.length > MAX_BYTES) throw new Unreadable(`more than ${MAX_BYTES} bytes`);
  let text;
  try {
    text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(raw);
  } catch {
    throw new Unreadable('not UTF-8');
  }
  let at = 0;
  const next = () => {
    TOKEN.lastIndex = at;
    const m = TOKEN.exec(text);
    if (!m) throw new Unreadable(`not JSON at ${at}`);
    at = TOKEN.lastIndex;
    return m;
  };
  const value = (m, depth) => {
    if (m[2] !== undefined) return JSON.parse(m[2]);
    if (m[3] !== undefined) return Number(m[3]);
    if (m[4] !== undefined) return JSON.parse(m[4]);
    if ((m[1] !== '{' && m[1] !== '[') || depth > PARSE_DEPTH) throw new Unreadable(`not JSON at ${at}`);
    const object = m[1] === '{';
    const out = object ? new Pairs() : [];
    m = next();
    if (m[1] === (object ? '}' : ']')) return out;
    for (;;) {
      let item;
      if (object) {
        if (m[2] === undefined || next()[1] !== ':') throw new Unreadable(`not JSON at ${at}`);
        item = [JSON.parse(m[2]), value(next(), depth + 1)];
      } else {
        item = value(m, depth + 1);
      }
      out.push(item);
      const end = next()[1];
      if (end === (object ? '}' : ']')) return out;
      if (end !== ',') throw new Unreadable(`not JSON at ${at}`);
      m = next();
    }
  };
  const card = value(next(), 1);
  if (/[^ \t\n\r]/.test(text.slice(at))) throw new Unreadable(`not JSON at ${at}`);
  if (!(card instanceof Pairs)) throw new Unreadable('the card is not a JSON object');
  return card;
}

const wellFormed = (s) => !/[\ud800-\udfff]/u.test(s);
const at = (path, name) => `${path}/${String(name).replaceAll('~', '~0').replaceAll('/', '~1')}`;
const empty = (v) => v === null || v === '' || (Array.isArray(v) && v.length === 0);

function members(v, path, out) {
  const seen = new Map();
  for (const [name, x] of v) {
    if (!wellFormed(name)) {
      out.push([path, 'text']);
      continue;
    }
    if (seen.has(name)) out.push([at(path, name), 'duplicate']);
    else if (name === '' || name === '__proto__') out.push([at(path, name), 'name']);
    seen.set(name, x);
  }
  return seen;
}

function data(v, path, depth, out) {
  if (empty(v)) out.push([path, 'empty']);
  else if (typeof v === 'string') {
    if (!wellFormed(v)) out.push([path, 'text']);
  } else if (typeof v === 'number') {
    if (!Number.isFinite(v) || (Number.isInteger(v) && !Number.isSafeInteger(v))) out.push([path, 'number']);
  } else if (Array.isArray(v)) {
    if (depth > MAX_DEPTH) {
      out.push([path, 'depth']);
      return;
    }
    for (const [k, x] of v instanceof Pairs ? members(v, path, out) : v.entries()) data(x, at(path, k), depth + 1, out);
  }
}

function typed(v, kind, path, depth, out) {
  if (empty(v)) out.push([path, 'empty']);
  else if (kind === 'string') {
    if (typeof v !== 'string') out.push([path, 'type']);
    else if (!wellFormed(v)) out.push([path, 'text']);
  } else if (kind === 'bool') {
    if (typeof v !== 'boolean') out.push([path, 'type']);
  } else if (!Array.isArray(v) || v instanceof Pairs === (kind[0] === '[')) out.push([path, 'type']);
  else if (depth > MAX_DEPTH) out.push([path, 'depth']);
  else if (kind === 'Struct') data(v, path, depth, out);
  else if (kind[0] === '[') v.forEach((x, i) => typed(x, kind.slice(1, -1), at(path, i), depth + 1, out));
  else if (kind[0] === '{') {
    for (const [name, x] of members(v, path, out)) typed(x, kind.slice(1, -1), at(path, name), depth + 1, out);
  } else message(v, kind, path, depth, out);
}

function message(v, kind, path, depth, out, skip = []) {
  const fields = new Map(Object.entries(SCHEMA[kind]));
  const seen = members(v, path, out);
  for (const [name, x] of seen) {
    if (skip.includes(name)) continue;
    const rule = fields.get(name);
    if (rule === undefined) {
      if (name !== '' && name !== '__proto__') out.push([at(path, name), 'undefined']);
    } else if (rule === 'bool' && x === false) out.push([at(path, name), 'default']);
    else typed(x, rule.replace(/[!?]$/, ''), at(path, name), depth + 1, out);
  }
  for (const [name, rule] of fields) if (rule.endsWith('!') && !seen.has(name)) out.push([at(path, name), 'absent']);
  if (ONE_OF.includes(kind) && seen.size !== 1) out.push([path, 'one-of']);
}

function protectedOk(text) {
  if (typeof text !== 'string' || !/^[A-Za-z0-9_-]+$/.test(text) || text.length % 4 === 1) return false;
  let head;
  try {
    head = read(Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0)));
  } catch {
    return false;
  }
  const h = new Map(head);
  const word = (k) => typeof h.get(k) === 'string' && h.get(k) !== '';
  return h.size === head.length && h.get('alg') === 'ES256' && !h.has('crit') && !h.has('b64') && word('kid') && word('typ')
    && (!h.has('jku') || typeof h.get('jku') === 'string');
}

function signatures(v, out) {
  if (!Array.isArray(v) || v instanceof Pairs || v.length === 0) {
    out.push(['/signatures', 'unsigned']);
    return;
  }
  v.forEach((s, i) => {
    const d = new Map(s instanceof Pairs ? s : []);
    if (d.size !== 2 || s.length !== 2 || !protectedOk(d.get('protected')) || typeof d.get('signature') !== 'string'
      || !/^[A-Za-z0-9_-]{86}$/.test(d.get('signature'))) out.push([`/signatures/${i}`, 'signature']);
  });
}

/** [[JSON Pointer, reason]] in the order met; empty means common form. guard also reads the signature entries. */
export function findings(raw, guard = false) {
  const card = read(raw);
  const out = [];
  message(card, 'AgentCard', '', 1, out, ['signatures']);
  if (guard) signatures(new Map(card).get('signatures'), out);
  return out;
}

/** RFC 8785, as text. JavaScript's own strings and numbers are the ones it asks for. */
function jcs(v) {
  if (v instanceof Pairs) {
    const seen = [...new Map(v)].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return `{${seen.map(([k, x]) => `${JSON.stringify(k)}:${jcs(x)}`).join(',')}}`;
  }
  return Array.isArray(v) ? `[${v.map(jcs).join(',')}]` : JSON.stringify(v);
}

/** The bytes a signature over this card covers. Throws when the card is not in common form: then there is no single
 *  answer. */
export function covered(raw) {
  const bad = findings(raw);
  if (bad.length) throw new Error(`not in common form: ${bad[0].join(' ')}`);
  return new TextEncoder().encode(jcs(Pairs.from(read(raw).filter(([name]) => name !== 'signatures'))));
}

// Members of A2A 0.3 that 1.0 defines under another name: common_form.py says when written() keeps one.
const MOVED = new Map([['AgentCard security', 'securityRequirements'], ['AgentSkill security', 'securityRequirements'],
  ['AgentCard supportsAuthenticatedExtendedCard', 'capabilities.extendedAgentCard']]);
const LEFT_OUT = 'left out', WRITTEN = 'written as {"streaming": false}';   // what written() does to a member

/** The card says x under this 0.3 name, and nothing in the place 1.0 has for it. */
function onlyThere(v, kind, name, x) {
  const to = MOVED.get(`${kind} ${name}`);
  if (to === undefined || x === false || empty(x)) return false;
  for (const part of to.split('.')) v = v instanceof Pairs ? new Map(v).get(part) ?? null : null;
  return empty(v);
}

/** v, a value of the type kind, without what says nothing. No entry of a list or a map is taken out. */
function plain(v, kind, path, drop, done) {
  if (Object.hasOwn(SCHEMA, kind)) return v instanceof Pairs ? plainMessage(v, kind, path, drop, done) : v;
  if (!Array.isArray(v) || !'[{'.includes(kind[0]) || v instanceof Pairs !== (kind[0] === '{')) return v;
  const out = kind[0] === '{' ? new Pairs() : [];
  for (const [k, x] of kind[0] === '{' ? v : v.entries()) {
    let own = [];
    let y = plain(x, kind.slice(1, -1), at(path, k), drop, own);
    if (empty(y)) [y, own] = [x, []];   // it would be an empty entry: it stays as it was, and findings() names it
    out.push(kind[0] === '{' ? [k, y] : y);
    done.push(...own);
  }
  return out;
}

function plainMessage(v, kind, path, drop, done) {
  const out = new Pairs();
  for (const [name, x] of v) {
    const rule = Object.hasOwn(SCHEMA[kind], name) ? SCHEMA[kind][name] : undefined;
    const here = at(path, name);
    if (kind === 'AgentCard' && name === 'signatures') {
      done.push([here, 'signatures', LEFT_OUT]);
      continue;
    }
    if (rule === undefined) {
      if (drop && name !== '' && name !== '__proto__' && !onlyThere(v, kind, name, x)) done.push([here, 'undefined', LEFT_OUT]);
      else out.push([name, x]);
      continue;
    }
    if (rule === 'bool' && x === false) {
      done.push([here, 'default', LEFT_OUT]);
      continue;
    }
    let own = [];
    let y = plain(x, rule.replace(/[!?]$/, ''), here, drop, own);
    if (empty(y)) {
      if (name === 'capabilities' && y instanceof Pairs) {              // REQUIRED, and this says the same to a client
        y = Pairs.of(['streaming', false]);
        own.push([here, 'empty', WRITTEN]);
      } else if (rule.endsWith('!') || ONE_OF.includes(kind)) {         // its absence would be an error, or another meaning
        [y, own] = [x, []];
      } else {
        done.push(...own, [here, 'empty', LEFT_OUT]);
        continue;
      }
    }
    out.push([name, y]);
    done.push(...own);
  }
  return out;
}

/** Two spaces a level; with pad '' all on one line. */
function pretty(v, pad = '\n') {
  const [inner, colon] = pad ? [`${pad}  `, ': '] : ['', ':'];
  if (v instanceof Pairs && v.length) return `{${v.map(([k, x]) => inner + JSON.stringify(k) + colon + pretty(x, inner)).join(',')}${pad}}`;
  if (Array.isArray(v) && v.length) return `[${v.map((x) => inner + pretty(x, inner)).join(',')}${pad}]`;
  return jcs(v);
}

/** [the card written in common form, as text ending in a line feed, or null, [[JSON Pointer, reason, what was done]],
 *  [[JSON Pointer, reason]] that only the author can settle: with any, there is no text]. Throws Unreadable.
 *  common_form.py says what may be left out and what may not; dropUndefined also leaves out the members A2A 1.0 does not
 *  define, which 0.3 clients may read. */
export function written(raw, dropUndefined = false) {
  const done = [], left = [];
  const card = plainMessage(read(raw), 'AgentCard', '', dropUndefined, done);
  message(card, 'AgentCard', '', 1, left);
  if (left.length) return [null, done, left];
  for (const pad of ['\n', '']) {
    const text = `${pretty(card, pad)}\n`;
    if (new TextEncoder().encode(text).length <= MAX_BYTES) return [text, done, left];
  }
  return [null, done, [['', 'size']]];
}

/** What a reason means at this place. */
export function because(path, why) {
  const kind = /^\/skills\/[0-9]+\//.test(path) ? 'AgentSkill' : 'AgentCard';
  const to = why === 'undefined' ? MOVED.get(`${kind} ${path.replace(/^\/(skills\/[0-9]+\/)?/, '')}`) : undefined;
  return SAY[why] + (to ? `: in 1.0 it is ${to}` : '');
}

function write(raw, drop) {
  const [text, done, left] = written(raw, drop);
  const say = (path, why, more) => console.error(`${JSON.stringify(path || '/')}\t${why}\t${more}`);
  for (const [path, why] of left) say(path, why, because(path, why));
  if (left.length && !drop && !written(raw, true)[2].length) {
    console.error('--write --drop-undefined leaves these out; a client of A2A 0.3 may read them');
  }
  if (text === null) return 1;
  for (const [path, why, what] of done) say(path, why, what + (why === 'signatures' ? `; ${SAY[why]}` : ''));
  process.stdout.write(text);
  return 0;
}

async function main(argv) {
  const mode = ['--guard', '--bytes', '--write'].includes(argv[0]) ? argv[0] : '';
  const drop = mode === '--write' && argv[1] === '--drop-undefined';
  const args = argv.slice((mode ? 1 : 0) + (drop ? 1 : 0));
  if (args.length !== 1 || args[0].startsWith('--')) {
    console.error('node common_form.mjs [--guard | --bytes | --write [--drop-undefined]] CARD.json');
    return 2;
  }
  let raw, bad;
  try {
    raw = (await import('node:fs')).readFileSync(args[0]);
    if (mode === '--write') return write(raw, drop);
    bad = findings(raw, mode === '--guard');
  } catch (e) {
    console.error(`unreadable: ${e.message}`);
    return 2;
  }
  for (const [path, why] of bad) {
    (mode === '--bytes' ? console.error : console.log)(`${JSON.stringify(path || '/')}\t${why}\t${because(path, why)}`);
  }
  if (bad.length) return 1;
  if (mode === '--bytes') process.stdout.write(covered(raw));
  else console.log('common form');
  return 0;
}

if (typeof process !== 'undefined' && process.argv?.[1] && import.meta.url.endsWith('/common_form.mjs')
  && (await import('node:url')).pathToFileURL((await import('node:fs')).realpathSync(process.argv[1])).href === import.meta.url) {
  process.exitCode = await main(process.argv.slice(2));
}
