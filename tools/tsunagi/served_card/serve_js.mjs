// TSUNAGI served card: one signed Agent Card, signed and served by the official A2A JS SDK's own server.
//
// served.py runs it with Node on the SDK's built package, in a checkout of a2aproject/a2a-js (npm ci, npm run build):
//
//     node <board>/served_card/serve_js.mjs <SDK checkout> KIND PORT KEY.pem cards.json
//
// KIND is plain, typed, scheme, scheme_typed, dual or broken (cards.json). plain, scheme and dual are the card's JSON,
// handed over as it is; typed is the same content written as the SDK's TypeScript type AgentCard asks for it (every
// member that is not optional, written); scheme_typed is scheme with the scheme written as that type has it
// ({scheme: {$case, value}}). The card is signed with generateAgentCardSignature (ES256, the published test key, kid
// hs-interop-test-v1) and served on 127.0.0.1:PORT by agentCardHandler on an Express app, with legacyCompat enabled
// for dual. broken is plain with its name changed after signing. The program decides nothing: served.py reads what
// the server writes.
import { readFileSync } from 'node:fs';
import { createPrivateKey } from 'node:crypto';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const KID = 'hs-interop-test-v1';
const [sdkDir, kind, port, keyPath, cardsPath] = process.argv.slice(2);
if (!sdkDir || !kind || !port || !keyPath || !cardsPath) {
  console.error('usage: node serve_js.mjs <SDK checkout> KIND PORT KEY.pem cards.json');
  process.exit(2);
}
const impl = resolve(sdkDir);
const sdk = await import(pathToFileURL(join(impl, 'dist', 'index.js')).href);
const server = await import(pathToFileURL(join(impl, 'dist', 'server', 'express', 'index.js')).href);
const express = createRequire(join(impl, 'package.json'))('express');
const cards = JSON.parse(readFileSync(cardsPath, 'utf8'));
const copy = (v) => JSON.parse(JSON.stringify(v));

let card;
if (kind === 'plain' || kind === 'broken') {
  card = copy(cards.plain);
} else if (kind === 'typed') {
  card = {
    name: 'Served card',
    description: 'A card served by an official A2A server',
    supportedInterfaces: [
      { url: 'https://example.com/a2a/v1', protocolBinding: 'JSONRPC', tenant: '', protocolVersion: '1.0' },
    ],
    provider: undefined,
    version: '1.0.0',
    capabilities: { streaming: true, extensions: [] },
    securitySchemes: {},
    securityRequirements: [],
    defaultInputModes: ['text/plain'],
    defaultOutputModes: ['text/plain'],
    skills: [
      {
        id: 'probe',
        name: 'Probe',
        description: 'Answers a probe',
        tags: ['probe'],
        examples: [],
        inputModes: [],
        outputModes: [],
        securityRequirements: [],
      },
    ],
    signatures: [],
  };
} else if (kind === 'scheme') {
  card = { ...copy(cards.plain), ...copy(cards.scheme) };
} else if (kind === 'scheme_typed') {
  card = {
    ...copy(cards.plain),
    securitySchemes: {
      apiKey: {
        scheme: { $case: 'apiKeySecurityScheme', value: { description: '', location: 'header', name: 'X-API-Key' } },
      },
    },
    securityRequirements: copy(cards.scheme.securityRequirements),
  };
} else if (kind === 'dual') {
  card = copy(cards.plain);
  card.supportedInterfaces.push(...copy(cards.dual.supportedInterfaces));
} else {
  console.error(`KIND is plain, typed, scheme, scheme_typed, dual or broken, not ${kind}`);
  process.exit(2);
}

const sign = sdk.generateAgentCardSignature(createPrivateKey(readFileSync(keyPath)), {
  alg: 'ES256',
  kid: KID,
  typ: 'JOSE',
});
let signed = await sign(card);
if (kind === 'broken') {
  signed = { ...signed, name: cards.broken_name };
}

const options = { agentCardProvider: async () => signed };
if (kind === 'dual') {
  options.legacyCompat = { enabled: true };
}
const app = express();
app.use('/.well-known/agent-card.json', server.agentCardHandler(options));
app.listen(Number(port), '127.0.0.1');
