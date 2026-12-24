
// The page around the program above. It only shows what findings(), written() and covered() answer; every text from a card
// is put in as text, never as markup.
{
  const $ = (id) => document.getElementById(id);
  const MOST = 200;                       // places shown; the count is always the full one
  const EXAMPLE = `{
  "name": "Example booking agent",
  "description": "Books a meeting room and tells you when it is free.",
  "url": "https://agent.example.com/a2a",
  "supportedInterfaces": [
    {
      "url": "https://agent.example.com/a2a",
      "protocolBinding": "JSONRPC",
      "protocolVersion": "1.0"
    }
  ],
  "provider": { "organization": "Example Ltd", "url": "https://example.com" },
  "version": "1.4.0",
  "documentationUrl": "",
  "capabilities": {},
  "securitySchemes": {
    "key": { "apiKeySecurityScheme": { "location": "header", "name": "X-API-Key" } }
  },
  "defaultInputModes": ["text/plain"],
  "defaultOutputModes": ["text/plain"],
  "skills": [
    {
      "id": "book",
      "name": "Book a room",
      "description": "Finds a free room for a time and a number of people, and books it.",
      "tags": ["calendar", "rooms"],
      "examples": []
    }
  ]
}
`;
  let file = null;                        // the bytes of a file as opened, until its text is changed here
  let text = '', plainCard = '', signed = '', turn = 0;

  const put = (el, s) => { el.textContent = s; };
  const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  /** Where each member is written in the text: JSON Pointer to [start, end]. The text has been read, so it is JSON. */
  function places(source) {
    const found = new Map();
    let i = 0;
    const next = () => {
      TOKEN.lastIndex = i;
      const m = TOKEN.exec(source);
      i = TOKEN.lastIndex;
      return m;
    };
    const start = (m) => i - (m[1] ?? m[2] ?? m[3] ?? m[4]).length;
    const walk = (m, path, from) => {
      const s = from ?? start(m);
      if (m[1] === '{' || m[1] === '[') {
        const object = m[1] === '{';
        m = next();
        for (let n = 0; m[1] !== '}' && m[1] !== ']'; n += 1) {
          if (m[1] === ',') m = next();
          if (object) {
            const s2 = start(m), name = JSON.parse(m[2]);
            next();
            walk(next(), at(path, name), s2);
          } else walk(m, at(path, n));
          m = next();
        }
      }
      found.set(path, [s, i]);
    };
    walk(next(), '');
    return found;
  }

  function show(path, where) {
    let p = path;
    while (!where.has(p) && p !== '') p = p.slice(0, p.lastIndexOf('/'));   // an absent member: the object it is missing from
    const [s, e] = where.get(p);
    const box = $('card');
    box.focus();
    box.setSelectionRange(s, s);
    box.scrollTop = Math.max(0, (box.value.slice(0, s).split('\n').length - 3) * parseFloat(getComputedStyle(box).lineHeight));
    box.setSelectionRange(s, e);
  }

  function rows(list, items, make) {
    list.replaceChildren(...items.slice(0, MOST).map((x) => {
      const li = document.createElement('li');
      li.append(...make(x));
      return li;
    }));
    if (items.length > MOST) {
      const li = document.createElement('li');
      put(li, `and ${items.length - MOST} more`);
      list.append(li);
    }
  }
  const line = (s) => {
    const el = document.createElement('span');
    put(el, s);
    return el;
  };
  const named = (path) => {
    const el = line(path || '/');
    el.className = 'where';
    el.translate = false;
    return el;
  };

  function check() {
    const raw = file ?? new TextEncoder().encode(text);
    const say = document.querySelector('.say');
    const guard = $('guard').checked, drop = $('drop').checked;
    let bad, made, common = false;          // common: every reading gives the same bytes for the card as it is
    [plainCard, signed] = ['', ''];
    put($('copied'), '');
    put($('copied-jcs'), '');
    try {
      if (!raw.length) throw new Unreadable('nothing here yet');
      bad = findings(raw, guard);
      made = written(raw, drop);
    } catch (e) {
      say.className = 'say bad';
      put($('verdict'), raw.length ? 'Not readable' : 'No card yet');
      put($('more'), raw.length ? `${e.message[0].toUpperCase()}${e.message.slice(1)}.` : 'Paste an Agent Card, or open a file.');
      $('list').replaceChildren();
      [bad, made] = [null, [null, [], []]];
    }
    if (bad) {
      say.className = bad.length ? 'say bad' : 'say';
      const members = bad.filter(([, why]) => !['signature', 'unsigned'].includes(why)).length;
      common = members === 0;
      put($('verdict'), bad.length ? count(bad.length, 'place', 'places') : 'Common form');
      put($('more'), members ? 'where readers of section 8.4.1 can differ. Choose one to see it in the card.'
        : bad.length ? 'in the signature entries that not every SDK accepts.'
          : guard ? 'Every reading gives the same bytes, and a valid signature covers every member of this card but its signatures. The signature itself is not checked here.'
            : 'Every reading of section 8.4.1 gives the same bytes for this card.');
      let where = null;
      rows($('list'), bad, ([path, why]) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.translate = false;                // a name of the card's: a browser that translates the page leaves it
        put(b, path || '/');
        b.addEventListener('click', () => show(path, where ??= places($('card').value)));
        return [b, line(because(path, why))];
      });
    }
    const [out, done, left] = made;
    const last = left.length && !drop && bad && !written(raw, true)[2].length;
    put($('write-say'), !bad ? '' : out === null && common
      ? 'This card is already in common form: sign it as it is. Written again, with its numbers as RFC 8785 writes them, it would be larger than 1 MiB.'
      : out === null
      ? `${count(left.length, 'place needs', 'places need')} your decision before the card can be written.${last ? ` The box below settles ${left.length === 1 ? 'it' : 'all of them'}.` : ''}`
      : done.length ? 'Sign this one. What was left out says nothing under A2A 1.0, or is what you chose to leave out.' : 'Nothing to change.');
    rows($('done'), out !== null ? done : common ? [] : left, ([path, why, what]) => [named(path), line(what ? what + (why === 'signatures' ? `; ${SAY[why]}` : '') : because(path, why))]);
    plainCard = out ?? '';
    put($('out'), plainCard);
    $('out').hidden = $('copy').disabled = $('save').disabled = !out;
    $('out').hidden = !out;
    const cover = out ? covered(new TextEncoder().encode(out)) : common ? covered(raw) : null;
    $('bytes').hidden = !cover;
    turn += 1;
    if (!cover) return;
    signed = new TextDecoder().decode(cover);
    put($('jcs'), signed);
    put($('len'), count(cover.length, 'byte', 'bytes'));
    put($('sha'), '');
    const mine = turn;
    if (globalThis.crypto?.subtle) {
      crypto.subtle.digest('SHA-256', cover).then((d) => {
        if (mine === turn) put($('sha'), [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join(''));
      });
    } else put($('sha'), 'not available in this browser here');
  }

  let wait;
  $('card').addEventListener('input', () => {
    [file, text] = [null, $('card').value];
    put($('what'), 'Checked as you type.');
    clearTimeout(wait);
    wait = setTimeout(check, text.length > 50000 ? 400 : 60);
  });
  async function open(f) {
    if (!f) return;
    file = new Uint8Array(await f.slice(0, MAX_BYTES + 1).arrayBuffer());
    $('card').value = text = new TextDecoder().decode(file);
    put($('what'), `${f.name}, ${count(f.size, 'byte', 'bytes')}, read as it is.`);
    check();
  }
  $('file').addEventListener('change', () => { open($('file').files[0]); $('file').value = ''; });
  addEventListener('dragover', (e) => e.preventDefault());
  addEventListener('drop', (e) => { e.preventDefault(); open(e.dataTransfer?.files[0]); });
  $('clear').addEventListener('click', () => {
    [file, text] = [null, ''];
    $('card').value = '';
    put($('what'), 'Paste an Agent Card, or open a file.');
    check();
    $('card').focus();
  });
  $('guard').addEventListener('change', check);
  $('drop').addEventListener('change', check);
  const copy = (button, get, say) => $(button).addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(get());
      put($(say), 'Copied.');
    } catch {
      put($(say), 'The browser did not allow it: select the text and copy it.');
    }
  });
  copy('copy', () => plainCard, 'copied');
  copy('copy-jcs', () => signed, 'copied-jcs');
  $('save').addEventListener('click', () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([plainCard], { type: 'application/json' }));
    a.download = 'agent-card.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  });
  $('card').value = text = EXAMPLE;
  check();
}
