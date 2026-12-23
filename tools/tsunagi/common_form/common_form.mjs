// Is this A2A 1.0 Agent Card written so that every reading of section 8.4.1 gives the same signed bytes?
// The same check as common_form.py beside it, with the same answers; that file says what common form is and what it does
// not say. No dependency and no network: findings() and covered() run in Node 20 or later and in a browser, on the
// card's bytes as received (a Uint8Array).
//
//     node common_form.mjs [--guard | --bytes] CARD.json     exit 0: common form; 1: not, with every reason; 2: unreadable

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
  "signature": "a signature entry is {protected, signature}, and its protected header holds alg ES256, kid and typ, and neither crit nor b64",
  "unsigned": "the card carries no signature"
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

async function main(argv) {
  const mode = ['--guard', '--bytes'].includes(argv[0]) ? argv[0] : '';
  const args = mode ? argv.slice(1) : argv;
  if (args.length !== 1 || args[0].startsWith('--')) {
    console.error('node common_form.mjs [--guard | --bytes] CARD.json');
    return 2;
  }
  let raw, bad;
  try {
    raw = (await import('node:fs')).readFileSync(args[0]);
    bad = findings(raw, mode === '--guard');
  } catch (e) {
    console.error(`unreadable: ${e.message}`);
    return 2;
  }
  for (const [path, why] of bad) {
    (mode === '--bytes' ? console.error : console.log)(`${JSON.stringify(path || '/')}\t${why}\t${SAY[why]}`);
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
