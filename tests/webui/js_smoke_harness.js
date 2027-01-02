// tests/webui/js_smoke_harness.js — [1.0.0.51 → 1.0.0.52] THE RENDERER
// SMOKE GATE.
//
// z.ai's P1 on the 50 reviews shipped because NO test executes a single
// line of JavaScript: the intradiário delegation block was pasted into
// renderProventos, whose scope chain has no `which` — the pane died on
// every healthy payload with ReferenceError while 1800 python pins
// stayed green (the static-asset pins only grep strings).
//
// What this harness does (run by tests/webui/test_js_smoke.py; the
// module SKIPS cleanly when node is absent — the §16 pattern):
//   1. THE SYNTAX GATE — every webui/js module must parse (new
//      Function compiles it; a broken module never even loads).
//   2. THE RENDERER RUN — the live-family renderers (the carteira
//      page's live/proventos family + the company page's valuation
//      renderer, [1.0.0.52]) are EXTRACTED from their modules and
//      called with REAL fixtures: every run must complete without
//      throwing.
//   3. THE FREE-VARIABLE LEDGER — the extracted function runs inside
//      `with (fixtures) { with (magic) { … } }`: `magic` is a Proxy
//      that synthesizes a stub for ANY name the function resolves and
//      RECORDS it. The renderer's free names are its real closure
//      contract (st, $, esc, kpiCardsHtml, …) — the pin keeps the
//      golden set, so a future mispaste (a `which` that belongs to a
//      SIBLING function's scope) appears in the ledger as a NEW name
//      and the gate fails naming it — the exact 50 class, owned.
//      [1.0.0.52] THE WRITE LEDGER (claude's P2 on 51): a WRITE that
//      resolves through the scope to a synthesized name (an
//      undeclared `zzX = 1;` pasted into a renderer) is recorded too
//      — the read-only ledger let the write class pass green.
//
// [1.0.0.52] THE MASK AND THE DECLARED-NAMES WALK GREW THE EYES THE
// 51 REVIEWS NAMED (deepseek's P3 + openai's P2 + z.ai's F-3):
//   · regex literals no longer flip the mask into string mode (a
//     `/}/` used to mis-bound the extracted body);
//   · nested template literals ride an interpolation stack;
//   · `var a = 1, b = 2;` claims BOTH declarators (the second used to
//     be stub-shadowed by the with-proxy);
//   · destructuring heads (`const {labels, cum} = …`) claim their
//     pattern identifiers.
//
// Usage: node tests/webui/js_smoke_harness.js <repo_root> [--print-ledger]

'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(process.argv[2] || '.');
const PRINT_LEDGER = process.argv.includes('--print-ledger');
const MODULES_DIR = path.join(ROOT, 'webui', 'static', 'js', 'modules');
// an optional override for the carteira module (the mispaste-regression
// pin drives a doctored COPY through the same gate and asserts the
// ledger names the free variable). [1.0.0.52] the flag never rides
// here — `node harness.js . --print-ledger` used to try opening the
// FLAG as the module file (ENOENT; the original shape's own bug).
const _argv3 = process.argv[3];
const CARTEIRA = (_argv3 && !_argv3.startsWith('--'))
  ? path.resolve(_argv3)
  : path.join(MODULES_DIR, '70-carteira-page.js');

// ── 1. the syntax gate ─────────────────────────────────────────────────────
function syntaxGate() {
  const out = [];
  for (const f of fs.readdirSync(MODULES_DIR).filter((n) => n.endsWith('.js'))) {
    const full = path.join(MODULES_DIR, f);
    try {
      // eslint-disable-next-line no-new-func
      new Function(fs.readFileSync(full, 'utf8'));
      out.push({ file: f, ok: true });
    } catch (e) {
      out.push({ file: f, ok: false, error: String(e) });
    }
  }
  return out;
}

// ── the string/comment/regex mask (brace matching over safe text) ───────────
// [1.0.0.52] THE MASK GREW TWO EYES (deepseek's P3 + openai's P2 on
// the 51 reviews, both found reading this harness):
//   · REGEX LITERALS — a `/}/` or `/"/` used to flip the mask into
//     string mode and the brace-matched extraction mis-bounded the
//     function body (cut short or swallowing the next function). A
//     `/` now opens a regex LITERAL only in VALUE position (after an
//     operator, an open bracket, or a keyword); after an identifier,
//     a number, `)`, `]` or a string it is DIVISION. Character
//     classes `[...]` inside the literal don't close it.
//   · NESTED TEMPLATE LITERALS — `` `a ${`b ${c}`} d` `` used to
//     close template mode at the INNER backtick; interpolations now
//     ride a STACK (`${` pushes a code context with its own brace
//     depth, the matching `}` pops back to the template).
function mask(src) {
  const out = src.split('');
  const n = src.length;
  let i = 0;
  let mode = 'code';      // code | line | block | sq | dq | tpl | re
  const tplStack = [];    // interpolation brace depths (${ … })
  let prev = '';          // the last significant CODE character
  let prevChar = '';      // [1.0.0.54] the raw PREVIOUS char (the
                          // property-run detector needs the char
                          // BEFORE the run's first identifier — prev
                          // is only assigned NON-whitespace, so at a
                          // run start it may hold something older)
  const blank = (idx) => { if (idx >= 0 && idx < n && src[idx] !== '\n') out[idx] = ' '; };
  // a `/` after these (or at the very start) opens a regex literal;
  // anything value-like before it means DIVISION
  const RE_AFTER = new Set([...'(:=,=!&|?{};+-*/%^~<>[']);
  const KEYWORDS = new Set(['return', 'typeof', 'instanceof', 'in',
    'of', 'new', 'delete', 'void', 'do', 'else', 'case', 'yield',
    'await', 'throw']);
  const isIdent = (ch) => /[\w$]/.test(ch || '');
  // [1.0.0.53] openai's P2 + z.ai's F-4 on the 52 reviews — the 52
  // keyword branch was DEAD CODE (`prev === ' '` never fired: prev
  // is only assigned NON-whitespace), so a `/` after `return` read
  // as division and its quotes/braces mis-bounded the extracted
  // body. The nearest identifier run owns the call now: the CURRENT
  // word mid-run, else the last COMPLETED word (whitespace closes a
  // run without erasing it — `x / 2` stays division, `return /re/`
  // is a regex, `x/2` reads the open run `x`).
  let word = '';          // the CURRENT identifier run
  let lastWord = '';      // the last COMPLETED run (keyword check)
  // [1.0.0.54] z.ai's F3 on the 53 reviews (RAN both counterexamples
  // against the real mask) — THE PROPERTY RUN: a run that follows a
  // '.' is a PROPERTY NAME, never a keyword. The 53 branch cleared
  // lastWord at the dot, but the run COMPLETING at the whitespace
  // promoted into lastWord anyway (``x.return / 2`` read "return"
  // → regex), and the space-free twin (``x.void/2``) failed because
  // the OPEN run itself read ``void``. Each run now carries its own
  // property flag, and the `/` verdict suppresses the keyword read
  // for a property run — property access stays DIVISION.
  let wordProp = false;       // the CURRENT run follows a '.'
  let lastWordProp = false;   // the last COMPLETED run did
  while (i < n) {
    const c = src[i];
    if (mode === 'line') {
      if (c === '\n') { mode = 'code'; prev = '\n'; }
      else blank(i);
      i += 1; continue;
    }
    if (mode === 'block') {
      if (c === '*' && src[i + 1] === '/') {
        blank(i); blank(i + 1); mode = 'code'; prev = '/';
        i += 2; continue;
      }
      blank(i); i += 1; continue;
    }
    if (mode === 'sq' || mode === 'dq' || mode === 'tpl') {
      const closer = mode === 'sq' ? "'" : (mode === 'dq' ? '"' : '`');
      if (c === '\\') {
        blank(i); if (i + 1 < n) blank(i + 1); i += 2; continue;
      }
      if (c === closer) {
        blank(i); mode = 'code'; prev = closer;
        i += 1; continue;
      }
      if (mode === 'tpl' && c === '$' && src[i + 1] === '{') {
        // an interpolation: CODE rides inside (nested templates,
        // strings and all) — push the template context, track braces
        blank(i); blank(i + 1);
        tplStack.push(0);
        mode = 'code'; prev = '{';
        i += 2; continue;
      }
      blank(i); i += 1; continue;
    }
    if (mode === 're') {
      if (c === '\\') {
        blank(i); if (i + 1 < n) blank(i + 1); i += 2; continue;
      }
      if (c === '[') {            // a character class: `/` inside is literal
        let j = i + 1;
        while (j < n && src[j] !== ']') {
          if (src[j] === '\\') j += 1;
          j += 1;
        }
        for (let k = i; k <= Math.min(j, n - 1); k += 1) blank(k);
        i = Math.min(j + 1, n);
        continue;
      }
      if (c === '/') {
        blank(i); mode = 'code'; prev = '/';
        i += 1;
        // the flags (gimsuyd) belong to the literal
        while (i < n && isIdent(src[i])) { blank(i); i += 1; }
        continue;
      }
      blank(i); i += 1; continue;
    }
    // ── code mode ──
    if (c === '/' && src[i + 1] === '/') {
      blank(i); blank(i + 1); mode = 'line'; i += 2; continue;
    }
    if (c === '/' && src[i + 1] === '*') {
      blank(i); blank(i + 1); mode = 'block'; i += 2; continue;
    }
    if (c === "'" || c === '"') {
      blank(i); mode = c === "'" ? 'sq' : 'dq'; i += 1; continue;
    }
    if (c === '`') {
      blank(i); mode = 'tpl'; i += 1; continue;
    }
    // [1.0.0.54] the keyword verdict is suppressed for a PROPERTY run
    // (z.ai's F3: `x.return / 2` and `x.void/2` are division — the
    // run after a '.' is a property name, never a keyword)
    const kwAfter = word
      ? (KEYWORDS.has(word) && !wordProp)
      : (KEYWORDS.has(lastWord) && !lastWordProp);
    if (c === '/' && (RE_AFTER.has(prev) || i === 0 || kwAfter)) {
      blank(i); mode = 're'; i += 1; continue;
    }
    if (c === '}' && tplStack.length) {
      const top = tplStack.length - 1;
      if (tplStack[top] === 0) {
        // the interpolation closes — back to its template
        tplStack.pop(); blank(i); mode = 'tpl'; prev = '}';
        i += 1; continue;
      }
      tplStack[top] -= 1; prev = '}'; i += 1; continue;
    }
    if (c === '{' && tplStack.length) tplStack[tplStack.length - 1] += 1;
    if (!/\s/.test(c)) {
      prev = c;
      if (isIdent(c)) {
        // a run STARTING after a '.' is a property name — the
        // keyword verdict never applies to it (z.ai's F3)
        if (!word) wordProp = (prevChar === '.');
        word += c;
      } else {
        // a '.' just passed: nothing to clear — the next run's own
        // wordProp owns the verdict (the 53 lastWord-clear died at
        // the whitespace that closed the property's run)
        wordProp = false;
        if (c !== '.' && word) { lastWord = word; lastWordProp = wordProp; }
        word = '';
      }
    } else if (word) {
      lastWord = word; lastWordProp = wordProp;
      word = ''; wordProp = false;
    }
    prevChar = c;
    i += 1;
  }
  return out.join('');
}

// ── 2. the named-function extractor (brace matched, masked scan) ───────────
function extract(src, msk) {
  const out = {};
  // [1.0.0.67] window.NAME = function (…) joins the extraction —
  // the loaders (loadHistSubtab, histPeriod, histRetry …) are
  // exported that way, and no gate had ever DRIVEN one (z.ai's F1
  // on the .66: the period bar was wired into the wrong loader and
  // shipped green).
  const re = /function\s+([A-Za-z_$][\w$]*)\s*\(|window\.([A-Za-z_$][\w$]*)\s*=\s*function\s*\(/g;
  let m;
  while ((m = re.exec(msk))) {
    const name = m[1] || m[2];
    let p = m.index + m[0].length;
    let depth = 1;
    while (p < msk.length && depth > 0) {
      if (msk[p] === '(') depth += 1;
      else if (msk[p] === ')') depth -= 1;
      p += 1;
    }
    const params = msk.slice(m.index + m[0].length, p - 1).trim();
    const b = msk.indexOf('{', p);
    if (b < 0) continue;
    let d = 1;
    let q = b + 1;
    while (q < msk.length && d > 0) {
      if (msk[q] === '{') d += 1;
      else if (msk[q] === '}') d -= 1;
      q += 1;
    }
    out[name] = {
      params: params ? params.split(',').map((s) => s.trim()) : [],
      body: src.slice(b + 1, q - 1), // the body, WITHOUT the outer braces
    };
  }
  return out;
}

// ── the stubs ───────────────────────────────────────────────────────────────
function makeElement() {
  return {
    innerHTML: '',
    textContent: '',
    value: '',
    hidden: false,
    style: {},
    dataset: {},
    _chart: null,
    destroy() {},
    update() {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    getAttribute() { return ''; },
    setAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    appendChild(c) { return c; },
    removeChild() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    contains() { return false; },
    getContext() { return null; },
  };
}

const stubCache = new Map();
function makeStub(name) {
  if (stubCache.has(name)) return stubCache.get(name);
  const el = makeElement();
  const stub = new Proxy(function stubFn() { return el; }, {
    get(t, k) {
      if (k === Symbol.toPrimitive) return () => '';
      if (k === 'toString') return () => '';
      if (k === 'valueOf') return () => 0;
      if (k === 'then') return () => el;
      if (k === 'destroy' || k === 'update' || k === 'addEventListener'
          || k === 'appendChild' || k === 'removeEventListener') {
        return () => {};
      }
      if (k === 'map' || k === 'forEach' || k === 'filter'
          || k === 'join' || k === 'slice' || k === 'concat') {
        return () => [];
      }
      if (k === 'length') return 0;
      return makeStub(name + '.' + String(k));
    },
    set() { return true; },
    apply() { return el; },
    construct() { return makeElement(); },
  });
  stubCache.set(name, stub);
  return stub;
}

// ── 3. the run + the free-variable ledger ──────────────────────────────────
function declaredNames(body, params) {
  // the names the function's OWN scope provides (var/let/const/
  // function declarations + its params + hoisted nested function
  // names): the with-proxy must never claim these — claiming them
  // shadows the function's own locals and every read answers a stub
  // (the harness's first shape: `j` itself was stubbed and the runs
  // exercised the error branches only).
  //
  // [1.0.0.52] TWO GAPS THE 51 REVIEWS NAMED (deepseek's P3 +
  // z.ai's F-3):
  //   · the SECOND+ declarator of a `var a = 1, b = 2;` list — `b`
  //     stayed a free name, the proxy stubbed it, the run silently
  //     answered wrong values and the ledger carried a spurious
  //     entry. Every declarator of a declaration is claimed now.
  //   · DESTRUCTURING heads (`const {labels, cum} = …`, `const [a, b]
  //     = …`) — every BINDING inside the pattern is claimed.
  //     [1.0.0.53] openai's P3 on the 52 reviews — the 52 walk added
  //     EVERY identifier in the pattern, so a property KEY
  //     (`{labels: localLabels}` claimed `labels` too) hid a genuine
  //     free reference from the ledger. The parser is CONSTRAINED
  //     now: it claims only what the pattern really BINDS (the value
  //     side of `key: target`, the shorthand names, the rest
  //     elements, the left of a default) and silently SKIPS anything
  //     it cannot safely interpret — an unparsed part under-claims
  //     (a spurious ledger entry, the safe direction), never hides a
  //     real free read (the over-claim was the bug).
  // Both walks stay textual (a nested function's declaration still
  // claims its name for the whole body — the documented limit); the
  // claims only ever name identifiers that literally appear as
  // declarations, so the golden-set diff still catches a change.
  const names = new Set(params);
  const re = /(?:^|[^\w$.])(?:var|let|const|function)\s+([A-Za-z_$][\w$]*)/g;
  let m;
  while ((m = re.exec(body))) names.add(m[1]);
  const dre = /(?:^|[^\w$.])(?:var|let|const)\s+([^;\n]+)[;\n]/g;
  while ((m = dre.exec(body))) {
    // ONE declarator at a time: the top-level commas split the
    // declaration, so a destructuring head never swallows its
    // siblings (`const {a, b} = x, c = 2;` claims a, b, c — never
    // the initializer `x`)
    for (const part of splitTop(m[1])) {
      const p = part.trim();
      const dmx = /^([\{\[][\s\S]*[\]\}])\s*=(?![=>])/.exec(p);
      if (dmx) { claimPattern(dmx[1], names); continue; }
      const dbx = /^([\{\[][\s\S]*[\]\}])$/.exec(p);
      if (dbx) { claimPattern(dbx[1], names); continue; }
      const pm = /^([A-Za-z_$][\w$]*)\s*(?:=|$)/.exec(p);
      if (pm) names.add(pm[1]);
    }
  }
  return names;
}

// [1.0.0.53] THE CONSTRAINED DESTRUCTURING GRAMMAR — see the walk
// above. `splitTop` cuts at depth-0 commas; `claimPattern` owns the
// ARRAY shape (holes, rests, defaults, nested patterns); `claimObj`
// owns the OBJECT shape (the KEY never binds — only the target after
// the depth-0 `:`, or the shorthand). Anything else is skipped.
function splitTop(seg) {
  const parts = [];
  let depth = 0, cur = '', q = '';
  for (const ch of seg) {
    if (q) { cur += ch; if (ch === q) q = ''; continue; }
    if (ch === '"' || ch === "'" || ch === '`') { q = ch; cur += ch; continue; }
    if ('([{'.includes(ch)) { depth += 1; cur += ch; continue; }
    if (')]}'.includes(ch)) { depth -= 1; cur += ch; continue; }
    if (ch === ',' && depth === 0) { parts.push(cur); cur = ''; continue; }
    cur += ch;
  }
  if (cur.trim()) parts.push(cur);
  return parts;
}
function claimTarget(tgt, names) {
  // one binding target: identifier · nested object pattern · nested
  // array pattern · anything else (computed/unknown) skipped.
  // [1.0.0.54] z.ai's F4-a on the 53 reviews (RAN the repro: `const
  // {a, b = 2, ...rest} = x` declared NOTHING) — the 53 order ran a
  // LAZY default-strip regex before the pattern match, and it cut
  // `{a, b ` off the head of an object pattern that carried a
  // default INSIDE — the whole pattern claimed nothing. The rule now:
  // a default is the DEPTH-0 `=` (quote-aware, ==/=>/<=/>=/!==/
  // ===/+= never split): `b = 2` → `b`, `{b} = {}` → `{b}`, and a
  // default INSIDE a pattern (`{a, b = 2, ...rest}`) sits at depth 1
  // — it never fires at this level, the recursion owns it.
  let t = tgt.trim();
  if (t.startsWith('...')) t = t.slice(3).trim();
  const eq = topLevelDefault(t);
  if (eq > 0) t = t.slice(0, eq).trim();
  // the COMPLETE target claims (identifier · object · array);
  // anything unparsed is skipped — under-claiming is the safe
  // direction (a spurious ledger entry, never a hidden free read)
  let pm = /^([A-Za-z_$][\w$]*)$/.exec(t);
  if (pm) { names.add(pm[1]); return; }
  pm = /^\{([\s\S]*)\}$/.exec(t);
  if (pm) { claimObj(pm[1], names); return; }
  pm = /^\[([\s\S]*)\]$/.exec(t);
  if (pm) { claimPattern(pm[1], names); }
}
function topLevelDefault(s) {
  // the index of a DEPTH-0 `=` that means "default" — -1 when none
  let depth = 0, q = '';
  for (let k = 0; k < s.length; k += 1) {
    const ch = s[k];
    if (q) { if (ch === q) q = ''; continue; }
    if (ch === '"' || ch === "'" || ch === '`') { q = ch; continue; }
    if ('([{'.includes(ch)) depth += 1;
    else if (')]}'.includes(ch)) depth -= 1;
    else if (ch === '=' && depth === 0) {
      const nx = s[k + 1] || '', pv = s[k - 1] || '';
      if (nx === '=' || nx === '>' || pv === '=' || pv === '!'
          || pv === '<' || pv === '>' || pv === '+' || pv === '-'
          || pv === '*' || pv === '/' || pv === '%' || pv === '&'
          || pv === '|' || pv === '^' || pv === '~') continue;
      return k;
    }
  }
  return -1;
}
function claimPattern(seg, names) {
  for (const raw of splitTop(seg)) claimTarget(raw, names);
}
function claimObj(seg, names) {
  for (const raw of splitTop(seg)) {
    const part = raw.trim();
    // the depth-0 `:` separates key from target — the KEY never binds
    let depth = 0, q = '', colon = -1;
    for (let k = 0; k < part.length; k += 1) {
      const ch = part[k];
      if (q) { if (ch === q) q = ''; continue; }
      if (ch === '"' || ch === "'" || ch === '`') { q = ch; continue; }
      if ('([{'.includes(ch)) depth += 1;
      else if (')]}'.includes(ch)) depth -= 1;
      else if (ch === ':' && depth === 0) { colon = k; break; }
    }
    if (colon >= 0) claimTarget(part.slice(colon + 1), names);
    else claimTarget(part, names);   // shorthand (or a hole — skips)
  }
}

function runRenderer(fns, fixtures, fnName, argExprs) {
  const label = argExprs.join(',');
  const fn = fns[fnName];
  if (!fn) {
    return { fn: fnName, label, error: 'function not found',
             synthesized: [], writes: [] };
  }
  const synth = [];
  // [1.0.0.52] claude's P2 on 51 — THE WRITE LEDGER: the 51 scope's
  // set trap accepted every write without recording, so a
  // `zzUndeclaredWrite = 1;` pasted into a renderer passed all three
  // gate tests (the recording proxy only sees EXECUTED reads). An
  // assignment that resolves through the with-scope to a name that
  // is neither a local, a fixture nor a global is a WRITE to a
  // synthesized name — the mispaste class, recorded now (the python
  // pin owns it: the write ledger must be empty).
  const writes = [];
  const own = declaredNames(fn.body, fn.params);
  const scope = new Proxy({}, {
    has(t, k) {
      if (typeof k !== 'string' || own.has(k)) return false;
      return (k in fixtures) || !(k in globalThis);
    },
    get(t, k) {
      if (typeof k !== 'string' || own.has(k)) return undefined;
      if (k in fixtures) return fixtures[k];
      if (k in globalThis) return globalThis[k];
      if (!synth.includes(k)) synth.push(k);
      return makeStub(k);
    },
    set(t, k) {
      if (typeof k === 'string' && !own.has(k)
          && !(k in fixtures) && !(k in globalThis)
          && !writes.includes(k)) writes.push(k);
      return true;
    },
  });
  let error = null;
  try {
    // the REAL function with the recording scope IN ITS OWN CHAIN:
    // `with` is lexical — the called function's body can never see a
    // caller's with — so the extracted body is compiled wrapped in
    // its OWN `with (scope)` and the scope rides as the last param.
    // The fixtures dict resolves first (st, the payloads), the
    // recording stub second, the real globals last (JSON, Math, …).
    const argVals = argExprs.map((e) =>
      Function('fixtures', `with (fixtures) { return (${e}); }`)(fixtures));
    const src = 'with (scope) {\n' + fn.body + '\n}';
    const real = Function.apply(
      null, fn.params.concat(['scope', src]));
    real.apply(null, argVals.concat([scope]));
  } catch (e) {
    error = String((e && e.stack) || e).split('\n').slice(0, 3).join(' | ');
  }
  return { fn: fnName, label, error,
           synthesized: synth.slice().sort(),
           writes: writes.slice().sort() };
}

// ── the fixtures (the live family's real payload shapes) ───────────────────
function buildFixtures() {
  const labels = ['2026-12-01', '2026-12-02', '2026-12-03'];
  const st = {
    provTab: 'visao',
    liveMensalMode: 'intradiario',
    liveYears: 1,
    liveMensalGen: 0,
    liveHistGen: 0,
    mixChart: null,
    tkChart: null,
  };
  return {
    st,
    LIVE_MENSAL: {
      month_ym: '2026-12',
      kpis: [{ label: 'K', value: '1', tooltip: 't' }],
      mensal_kpis: [{ label: 'M', value: '2', tooltip: 't' }],
      notes: ['nota'],
      mensal_notes: ['nota m'],
      month_series: {
        labels,
        cum: [1, 2, 3],
        ibov_cum: [1, 2, 3],
        sp_cum: [1, 2, 3],
      },
      ibov_ok: true,
      sp_ok: true,
    },
    MENSAL_NO_DATA: {
      no_data: true,
      note: 'sem pregões',
      years: 1,
      window_label: '2026',
      labels: [],
      month_ym: '2026-12',
    },
    LIVE_ANUAL: {
      year: 2026,
      window_label: '2026',
      kpis: [{ label: 'K', value: '1', tooltip: 't' }],
      year_series: { labels, gain: [10, -5, 0], equity: [1000, 995, 995] },
    },
    INTRA: {
      month_ym: '2026-12',
      labels,
      values: [1, 2, 3],
      ibov_values: [1, 2, 3],
      sp_values: [1, 2, 3],
      start_br: 'R$ 1.000,00',
      end_br: 'R$ 1.100,00',
      delta_br: '+R$ 100,00',
      bars: 120,
      notes: ['nota'],
    },
    PROV: { status: 'ok', kpis: [{ label: 'K', value: '1' }] },
    // [1.0.0.57] the proventos tick's own payload — the executed pin
    // for "a tick never blanks a working pane": the error body
    // returns at the opts.tick guard BEFORE any innerHTML/destroy
    // (openai's P2-2 + mistral's tick note, run-level now)
    PROV_ERR: { _error: 'boom' },
    // [1.0.0.52 → 1.0.0.53] the valuation overview's own shape — the
    // FLAT payload (the 52 ``tabs`` shape left with the round the
    // user reverted: "revert to just 1 page"; the renderer walks
    // the one page again).
    PANEL: makeElement(),
    VAL_FLAT: {
      status: 'ok',
      kpis: [{ label: 'K', value: '1', tooltip: 't' }],
      sections: [
        { type: 'table', title: 'T', columns: ['A', 'B'],
          rows: [['1', '2']] },
      ],
    },
  };
}

// ── main ───────────────────────────────────────────────────────────────────
const syntax = syntaxGate();
const carteiraSrc = fs.readFileSync(CARTEIRA, 'utf8');
const fns = extract(carteiraSrc, mask(carteiraSrc));
// [1.0.0.52] THE SECOND MODULE (claude's P3 on 51 — "the carteira
// module alone has 206 functions, and the other eight modules have
// no runtime cases"): 20-company-charts.js joins the run set — this
// round's headline change (the valuation TABS) lives in
// renderValSubtab, and the gate now executes it with both payload
// shapes instead of trusting the string pins.
const chartsPath = path.join(MODULES_DIR, '20-company-charts.js');
const chartsSrc = fs.readFileSync(chartsPath, 'utf8');
const chartFns = extract(chartsSrc, mask(chartsSrc));
const fixtures = buildFixtures();

// per-run fixture variants: the mensal family renders read st's mode
// — 'diario' walks the per-pregão body, 'intradiario' delegates to
// the intraday loader (both paths must run)
function withMode(mode) {
  return Object.assign({}, fixtures, {
    st: Object.assign({}, fixtures.st, { liveMensalMode: mode }),
  });
}
const RUNS = [
  // [1.0.0.57] renderProventos grew its SECOND param (opts — the
  // tick flag the error/empty guards read), so the run feeds it an
  // explicit empty object: the harness injects the recording scope
  // AFTER the declared params, and a one-arg run left scope
  // UNDEFINED (with (undefined) → "Cannot convert undefined or null
  // to object" — the run IS the shape pin for the signature).
  // The second run drives the tick contract itself: an error
  // payload under {tick: true} must return before the pane is
  // touched.
  ['renderProventos', ['PROV', '{}'], fixtures],
  ['renderProventos', ['PROV_ERR', '{tick: true}'], fixtures],
  ['renderLiveHistory', ["'mensal'", 'LIVE_MENSAL'], withMode('diario')],
  ['renderLiveHistory', ["'mensal'", 'MENSAL_NO_DATA'], withMode('diario')],
  ['renderLiveHistory', ["'mensal'", 'LIVE_MENSAL'], withMode('intradiario')],
  ['renderLiveHistory', ["'anual'", 'LIVE_ANUAL'], withMode('diario')],
  ['renderLiveMonthIntraday', ['INTRA'], withMode('intradiario')],
];
const runs = RUNS.map(([fnName, args, fx]) =>
  runRenderer(fns, fx, fnName, args));

// the company module's runs — the valuation renderer with both the
// FLAT and the TABS payload shapes
const CHART_RUNS = [
  ['renderValSubtab', ["'overview'", 'PANEL', 'VAL_FLAT']],
];
for (const [fnName, args] of CHART_RUNS) {
  runs.push(runRenderer(chartFns, fixtures, fnName, args));
}

// ── [1.0.0.67] THE LOADER RUNS (z.ai's ship-it-differently on the
// .66 reviews: "extend the JS smoke harness beyond renderers to the
// boot loaders — loadHistSubtab with a stubbed fetch, asserting the
// pane's DOM contract: sections render, and any new affordance the
// round introduced actually paints"). The .66's P1 (F1) shipped a
// period bar wired into the WRONG loader — every python pin green,
// the bar never rendered, because no gate ever DROVE a loader. ──────
function makeHistPanel() {
  const rec = { adj: [], html: '' };
  const panel = makeElement();
  panel.getAttribute = (n) => (n === 'data-ticker' ? 'PETR4' : null);
  panel.insertAdjacentHTML = (pos, html) => {
    rec.adj.push([pos, String(html)]);
  };
  Object.defineProperty(panel, 'innerHTML', {
    get: () => rec.html,
    set: (v) => { rec.html = String(v); },
    configurable: true,
  });
  return { panel, rec };
}

function runHistLoader(fnName, args, payload, opts) {
  const { panel, rec } = makeHistPanel();
  if (opts && opts.preloaded) rec.html = opts.preloaded;
  const doc = { getElementById: (id) =>
    (id === 'tab-hist-valuation' ? panel : null) };
  // a SYNCHRONOUS thenable — the .then chain completes inside the
  // call, so the run observes the painted pane without an event
  // loop: each .then invokes its callback NOW and hands back the
  // callback's own thenable (or a fresh one), the catch tail no-ops
  const syncThen = (value) => ({
    then: function (cb) {
      const next = cb(value);
      return (next && typeof next.then === 'function')
        ? next : syncThen(next);
    },
    catch: function () { return syncThen(value); },
  });
  const fx = Object.assign({}, fixtures, {
    document: doc,
    fetch: function () {
      return syncThen({ json: () => syncThen(payload) });
    },
    // the real bar builder's CONTRACT (class + data-hist-sub + one
    // pill per period, the active one marked) — a fixture twin, so
    // the run asserts the loader's OWN wiring, never the builder's
    // formatting
    histPeriodBarHtml: function (sub, periods, active) {
      return '<div class="opt-mat-bar hist-period-bar" data-hist-sub="'
        + sub + '">'
        + (periods || []).map(function (p) {
            return '<button class="prov-pill'
              + (p === active ? ' active' : '')
              + '" data-periodo="' + p + '">' + p + '</button>';
          }).join('') + '</div>';
    },
  });
  const run = runRenderer(chartFns, fx, fnName, args);
  const bar = rec.adj.filter((e) => /hist-period-bar/.test(e[1]));
  run.checks = {
    // the pane ends with the period bar riding FIRST, carrying the
    // payload's own periods and active pick (the .66's F1: the bar
    // landed in the valuation loader and never rendered at all)
    barPaintedFirst: bar.length > 0 && bar[0][0] === 'afterbegin'
      && /data-hist-sub="valuation"/.test(bar[0][1])
      && /data-periodo="1A"/.test(bar[0][1])
      && /data-periodo="5A"/.test(bar[0][1]),
    loaded: panel._loaded === true,
  };
  return run;
}

runs.push(runHistLoader(
  'loadHistSubtab', ["'valuation'", "undefined"], {
    status: 'ok', kpis: [], sections: [],
    periods: ['1A', '3A', '5A'], active_period: '5A',
  }, {}));

// _histFail's own run — the failed PERIOD refetch restores the last
// good render (bar included) + a retry line, never a stranded error
(function () {
  const { panel, rec } = makeHistPanel();
  panel._lastGood = '<div class="opt-mat-bar hist-period-bar"'
    + ' data-hist-sub="valuation">old</div>';
  // the panel rides through the fixtures dict (the arg expr resolves
  // it by name — runRenderer evaluates the args inside the scope)
  fixtures.HIST_FAIL_PANEL = panel;
  const run = runRenderer(chartFns, fixtures, '_histFail',
    ['HIST_FAIL_PANEL', "'valuation'", "'1A'",
     "'Erro: fonte fora do ar'"]);
  run.checks = {
    // the last good render (bar included) is back + the retry line
    // rides its top (openai's P2 on the .66: the wiped pane stranded
    // the error with no route back)
    restoredWithRetry:
      /hist-period-bar/.test(rec.html || '')
      && /Tentar novamente/.test((rec.adj[0] || ['', ''])[1] || ''),
    lastGoodCleared: panel._lastGood === null,
  };
  runs.push(run);
})();

// ── [1.0.0.68] THE POPSTATE RUN (mistral's F-1 pin shape on the .67:
// "a carteiraPop run over a stubbed history asserting the pane
// repaints on pop belongs in the same harness"). The .67 shipped the
// Alocação panes' URLs' PUSH half — the pop half parsed the perf/
// prov families only, so a Back from …/alocacao-setor to
// …/alocacao-liquidez early-returned with the DOM on the OLD pane.
// This run drives the REAL carteiraPop over a popped
// /webui/carteira/conta/<id>/alocacao-liquidez URL: the pane state
// must follow the URL and loadAlloc must repaint.
(function () {
  const calls = { loadAlloc: 0, loadPerf: 0, loadProventos: 0 };
  const st = {
    level: { kind: 'account', id: '1826e51756' },
    view: 'alloc', allocTab: 'setor', allocSector: 'X',
    perfTab: 'live', liveTab: 'diario', liveMensalMode: 'diario',
    provTab: 'visao',
  };
  const fx = Object.assign({}, fixtures, {
    document: { getElementById: (id) =>
      (id === 'carteira-root' ? {} : null) },
    location: {
      pathname: '/webui/carteira/conta/1826e51756/alocacao-liquidez',
    },
    st: st,
    CART_VIEW_IDS: { 'alocacao-liquidez': 'alloc',
                     'alocacao-setor': 'alloc', 'positions': 'positions' },
    loadAlloc: () => { calls.loadAlloc += 1; },
    loadPerf: () => { calls.loadPerf += 1; },
    loadProventos: () => { calls.loadProventos += 1; },
    switchView: () => {},
    goto: () => {},
  });
  const run = runRenderer(fns, fx, 'carteiraPop', []);
  run.checks = {
    allocRepaintsOnPop: st.allocTab === 'liq' && calls.loadAlloc === 1,
    sectorFilterCleared: st.allocSector === '',
  };
  runs.push(run);
})();

// ── [1.0.0.68] THE REJECTION RUN (deepseek's P3-1 on the .67): the
// .67's loader gates drove the SUCCESS order (a synchronous thenable)
// and _histFail directly — the loader's own .catch, the real async
// rejection path, never ran under the gate. A REJECTING thenable
// walks the exact chain the browser walks: each .then without a
// rejection handler propagates, the .catch tail invokes the real
// _histFail (injected from the module's own extraction), and the
// failed PERIOD refetch must restore the last good render + the
// retry line.
(function () {
  const { panel, rec } = makeHistPanel();
  const _lastGood = '<div class="opt-mat-bar hist-period-bar"'
    + ' data-hist-sub="valuation">old</div>';
  panel._loaded = true;
  panel._lastGood = _lastGood;
  rec.html = _lastGood;
  const err = new Error('fonte fora do ar');
  const syncThenLocal = (value) => ({
    then: function (cb) {
      const next = cb(value);
      return (next && typeof next.then === 'function')
        ? next : syncThenLocal(next);
    },
    catch: function () { return syncThenLocal(value); },
  });
  const syncRejecting = {
    then: function (onRes, onRej) {
      if (onRej) {
        const next = onRej(err);
        return (next && typeof next.then === 'function')
          ? next : syncThenLocal(next);
      }
      return syncRejecting;      // no rejection handler → propagate
    },
    catch: function (onRej) {
      const next = onRej(err);
      return (next && typeof next.then === 'function')
        ? next : syncThenLocal(next);
    },
  };
  const doc = { getElementById: (id) =>
    (id === 'tab-hist-valuation' ? panel : null) };
  const fx = Object.assign({}, fixtures, {
    document: doc,
    fetch: function () { return syncRejecting; },
    histPeriodBarHtml: function (sub, periods, active) {
      return '<div class="opt-mat-bar hist-period-bar" data-hist-sub="'
        + sub + '"></div>';
    },
    // the REAL _histFail, driven through the harness's own machinery
    // (the module's extracted body over the same panel)
    _histFail: function (p, sub, periodo, msg) {
      fx.HIST_REJ_PANEL = p;
      fx.HIST_REJ_MSG = msg;
      runRenderer(chartFns, fx, '_histFail',
        ['HIST_REJ_PANEL', "'valuation'", "'1A'", 'HIST_REJ_MSG']);
    },
  });
  const run = runRenderer(chartFns, fx, 'loadHistSubtab',
    ["'valuation'", "'1A'"]);
  run.checks = {
    rejectionRestoresLastGood:
      /hist-period-bar/.test(rec.html || '')
      && rec.adj.some((e) => /Tentar novamente/.test(e[1] || '')),
    loadingCleared: panel._loading === false,
  };
  runs.push(run);
})();

// ── [1.0.0.68] THE PURE-RUN executor — _valRangeSlice is a pure
// function (labels + range → {start, end}); the renderer machinery
// discards return values, so its own executor mirrors the same
// with-scope + ledger discipline and KEEPS the return value for the
// checks. The free names ride the same fixtures-first resolution.
function runPure(fns, fixtures, fnName, argExprs) {
  const fn = fns[fnName];
  const out = { fn: fnName, label: argExprs.join(','), error: null,
                synthesized: [], writes: [] };
  if (!fn) { out.error = 'function not found'; return out; }
  const synth = [];
  const own = declaredNames(fn.body, fn.params);
  const scope = new Proxy({}, {
    has(t, k) {
      if (typeof k !== 'string' || own.has(k)) return false;
      return (k in fixtures) || !(k in globalThis);
    },
    get(t, k) {
      if (typeof k !== 'string' || own.has(k)) return undefined;
      if (k in fixtures) return fixtures[k];
      if (k in globalThis) return globalThis[k];
      if (!synth.includes(k)) synth.push(k);
      return makeStub(k);
    },
    set() { return true; },
  });
  try {
    const argVals = argExprs.map((e) =>
      Function('fixtures', `with (fixtures) { return (${e}); }`)(fixtures));
    const src = 'with (scope) {\n' + fn.body + '\n}';
    const real = Function.apply(
      null, fn.params.concat(['scope', src]));
    out.result = real.apply(null, argVals.concat([scope]));
  } catch (e) {
    out.error = String((e && e.stack) || e).split('\n')[0];
  }
  out.synthesized = synth.slice().sort();
  return out;
}

// ── [1.0.0.68] THE ANNUAL-SLICE RUNS (deepseek's P2-3 + openai's
// P2 + mistral's F-6 — three reviews, one finding): a sub-year
// window over ANNUAL observations must answer the picked YEAR (the
// year in progress, else the latest), never the 21-trading-days
// tail (openai's repro: a 1M click over a series ending last year
// answered the WHOLE history). The label sets are built from the
// LIVE clock so the pin is stable on any day it runs.
(function () {
  const Y = new Date().getFullYear();
  // a series ending LAST year (no current-year point yet)
  const lastYearLabels = [];
  for (let y = Y - 9; y <= Y - 1; y += 1) lastYearLabels.push(String(y));
  // a series carrying the current year
  const withNowLabels = lastYearLabels.concat([String(Y)]);
  fixtures.SLICE_ANNUAL_LAST = { labels: lastYearLabels,
                                data: [lastYearLabels.map(() => 1)] };
  fixtures.SLICE_ANNUAL_NOW = { labels: withNowLabels,
                                data: [withNowLabels.map(() => 1)] };

  // 1M over a series ending last year → the LATEST annual point,
  // never the whole history (openai's exact repro)
  const r1 = runPure(chartFns, fixtures, '_valRangeSlice',
    ['SLICE_ANNUAL_LAST', "'1m'"]);
  r1.checks = {
    subyearPicksLatestYear:
      r1.result && r1.result.start === 8 && r1.result.end === 9
      && r1.result.annual_subyear === true
      && r1.result.annual_year === String(Y - 1),
  };
  runs.push(r1);

  // 6M over a series carrying the current year → THIS year's point
  const r2 = runPure(chartFns, fixtures, '_valRangeSlice',
    ['SLICE_ANNUAL_NOW', "'6m'"]);
  r2.checks = {
    subyearPicksCurrentYear:
      r2.result && r2.result.start === 9 && r2.result.end === 10
      && r2.result.annual_year === String(Y),
  };
  runs.push(r2);

  // 1A over annual data → the last ~12 months in YEARS (1-2 points),
  // never the trading-days tail
  const r3 = runPure(chartFns, fixtures, '_valRangeSlice',
    ['SLICE_ANNUAL_LAST', "'1y'"]);
  r3.checks = {
    oneYearCountsYears:
      r3.result && r3.result.start === 8 && r3.result.end === 9,
  };
  runs.push(r3);

  // the monthly labels keep the trading-month semantics (the same
  // walk the Inflação family owns — unchanged by the annual round)
  const mLabels = [];
  for (let i = 0; i < 24; i += 1) {
    const d = new Date();
    d.setDate(1);
    d.setMonth(d.getMonth() - (23 - i));
    mLabels.push(d.getFullYear() + '-' +
      ('0' + (d.getMonth() + 1)).slice(-2));
  }
  fixtures.SLICE_MONTHLY = { labels: mLabels, data: [mLabels.map(() => 1)] };
  const r4 = runPure(chartFns, fixtures, '_valRangeSlice',
    ['SLICE_MONTHLY', "'6m'"]);
  r4.checks = {
    // the boundary month rides INSIDE the window (the [v2.0.8]
    // day-1 fix: Jul..Jan inclusive = 7 labels of 24)
    monthlySixMonths: r4.result && r4.result.start === 17
      && r4.result.end === 24,
  };
  runs.push(r4);
})();

// ── [1.0.0.54] THE HARNESS'S OWN SELF-TEST ────────────────────────────────
// z.ai's ship-it-differently on the 53 reviews: "ship grammar fixes
// WITH their own counterexample pins — the two node repros are eight
// lines each and both fail the harness today". The repros ride the
// run's own findings (z.ai's F3 — `x.return / 2` and `x.void/2`
// masked as REGEXES; z.ai's F4-a — `const {a, b = 2, ...rest} = x`
// declared NOTHING) plus the standing regression shapes (the 51
// regex-after-return, the 52 multi-declarator + key-vs-target).
function selfTest() {
  const out = [];
  const t = (name, ok, detail) => out.push({ name, ok, detail });
  // F3: a keyword-named PROPERTY is division — the text after the
  // `/` must SURVIVE the mask (a wrongly-opened regex blanks it)
  t('mask: x.return / 2 is division (spaced)',
    mask('var z = x.return / 2; zzTail').includes('zzTail'));
  t('mask: x.void/2 is division (space-free)',
    mask('var z = x.void/2; zzTail').includes('zzTail'));
  // the true keyword case still opens a regex (the 51 fix's own
  // counterexample): the literal's contents are blanked, the tail
  // after the closing `/` survives
  const kw = mask('return /q/; zzTail');
  t('mask: return /q/ is a regex (the 51 counterexample)',
    kw.includes('zzTail') && !kw.includes('q'), kw);
  t('mask: a / b is division',
    mask('var y = a / b; zzTail').includes('zzTail'));
  // F4-a: the destructuring head with an INSIDE default claims every
  // binding (the 53 lazy default-strip dropped the whole pattern)
  const names54 = new Set();
  for (const part of ['const {a, b = 2, ...rest} = x, c = 3, d;']) {
    // one declarator list, the same walk declaredNames rides
    const dre = /(?:^|[^\w$.])(?:var|let|const)\s+([^;\n]+)[;\n]/g;
    const m = dre.exec(part);
    if (!m) { t('declaredNames: the F4-a head parses', false, part); break; }
    for (const seg of splitTop(m[1])) {
      const dmx = /^([\{\[][\s\S]*[\]\}])\s*=(?![=>])/.exec(seg.trim());
      if (dmx) { claimPattern(dmx[1], names54); continue; }
      const pm = /^([A-Za-z_$][\w$]*)\s*(?:=|$)/.exec(seg.trim());
      if (pm) names54.add(pm[1]);
    }
  }
  t('declaredNames: {a, b = 2, ...rest} + c = 3 + d claims a·b·rest·c·d',
    ['a', 'b', 'rest', 'c', 'd'].every((n) => names54.has(n)),
    [...names54].sort().join(','));
  // the key-vs-target rule keeps its 53 shape (a property KEY never
  // binds): localLabels claims, labels does not
  const namesKey = new Set();
  const dmx2 = /^([\{\[][\s\S]*[\]\}])\s*=(?![=>])/.exec(
    '{labels: localLabels} = x');
  if (dmx2) claimPattern(dmx2[1], namesKey);
  t('declaredNames: {labels: localLabels} claims only localLabels',
    namesKey.has('localLabels') && !namesKey.has('labels'),
    [...namesKey].sort().join(','));
  // the 52 multi-declarator keeps its claim (the sibling fix)
  const namesMulti = declaredNames('var e = 1, f = 2;\n', []);
  t('declaredNames: var e = 1, f = 2 claims BOTH',
    namesMulti.has('e') && namesMulti.has('f'),
    [...namesMulti].sort().join(','));
  return out;
}

// ── [1.0.0.54] THE DEAD-BRANCH DETECTOR (claude 2's P3 on the 53
// reviews: `if (false) { which.boom(); }` inside renderProventos
// passed all 8 gate tests — a paste hidden where no ledger can see
// it). A shipped module carries no literal-false branch: the
// detector walks the MASKED source (strings/comments/regexes are
// blanked, so a quoted "if (false)" never fires it) and names every
// literal-true/literal-false condition it finds.
// [1.0.0.55] openai's P3 on the 54 reviews — THE CONTRACT IS
// CONSTRAINED TO THE EXACT SIMPLE LITERAL, and the match is honest
// again: the 54 pattern accepted `&`/`;` right after the literal,
// so `if (true && ready)` — a LIVE condition — read as a dead
// branch (the false-positive class), while `if ((false))` read
// clean. The detector's contract is the simple-literal shape the
// pins drive: `if (false)` · `if (true)` · `if (!0)` · `if (!1)` ·
// `if (0)` · `if (1)` — the literal ALONE inside the parens,
// closed by `)`. Anything else (a compound condition, a wrapped
// literal, a comparison) is the parser's job, not a regex's —
// named on the record instead of half-detected.
// [1.0.0.56] deepseek's P3-1 — THE LOOP ARMS READ THEIR OWN LITERALS
// now: `while (1)` / `while (true)` / `for (;1;)` are LIVE idioms (a
// `break`/`return` owns the exit — the classic event-loop shape),
// so only the FALSY literals (!1 · false · 0) flag on while/for; the
// truthy ones would fail the JS gate on the next legitimate
// `while (1) { … }` with a "dead branch" verdict that is wrong. `if`
// keeps all six literal shapes (an `if (true)` is not dead either,
// but it IS the mispaste shape the 52 pin drove — the suspicion
// stays for the branch that never runs its else).
// [1.0.0.57] THE SUPPORTED GRAMMAR, NAMED EXACTLY (mistral's F4 +
// openai's P3-4 + z.ai's #9, all on the record): the detector is a
// regex, not a parser, and its contract is now explicit —
//   FLAGS   : `if (!0|!1|false|true|0|1)` (the mispaste shapes) ·
//             `while (!1|false|0)` · `for (0)` (the invalid-literal
//             shape, kept for compat) · `for (; !1|false|0 ;)` (the
//             [1.0.0.57] addition — the cond-slot literal the 56
//             regex missed because it required the literal right
//             after `(`).
//   SPARED  : `do { … } while (0)` — a do-while RUNS ITS BODY ONCE
//             (the 56 verdict "a loop that never runs its body" is
//             wrong for this form); the lookbehind excludes the
//             brace-less-body shape `do { … } while (0)`, a
//             nested-brace do-while would still false-positive
//             (outside the contract — the parser note below).
//   OUTSIDE : `0.0` · `0x0` · `0n` · `!true` · `while ("")` ·
//             `while (null)` · any compound/wrapped condition — a
//             parser-based check is the honest answer if the gate
//             ever needs those (openai's own note); named here so
//             "missed" is never confused with "clean".
function deadBranchGate() {
  const out = [];
  // the override module (the mispaste pin drives a doctored COPY
  // through the same gate) replaces its stock sibling — the
  // detector must scan what the gate actually runs
  const stock = fs.readdirSync(MODULES_DIR)
    .filter((n) => n.endsWith('.js'))
    .map((n) => [n, path.join(MODULES_DIR, n)]);
  const files = (CARTEIRA === path.join(MODULES_DIR, '70-carteira-page.js'))
    ? stock
    : stock.map(([n, p]) =>
        (p === path.join(MODULES_DIR, '70-carteira-page.js'))
          ? [n, CARTEIRA] : [n, p]);
  // [1.0.0.57] the loop arm runs with its own do-while spare (the
  // head test below), the if arm stays literal-only, and the NEW
  // for-cond arm catches `for ( ; lit ; )` — the shape the 56 regex
  // missed (it required the literal right after `(`)
  let m;
  for (const [f, full] of files) {
    const src = fs.readFileSync(full, 'utf8');
    const msk = mask(src);
    // the falsy-literal loop arm, with the do-while spare: a
    // do-while RUNS ITS BODY ONCE (however falsy the cond reads),
    // so a `while (0)` whose head ends in `do { … }` is spared —
    // the C-macro idiom is a statement, not a dead loop
    const reLoop = /(?:while|for)\s*\(\s*(?:!1|false|0)\s*\)/g;
    while ((m = reLoop.exec(msk))) {
      const head = msk.slice(Math.max(0, m.index - 200), m.index);
      if (/\bdo\s*\{[^{}]*\}\s*$/.test(head)) continue;   // do-while
      out.push({ file: f, at: m.index, found: m[0] });
    }
    const reIf = /\bif\s*\(\s*(?:!0|!1|false|true|0|1)\s*\)/g;
    while ((m = reIf.exec(msk))) {
      out.push({ file: f, at: m.index, found: m[0] });
    }
    // [1.0.0.57] the for-cond arm: `for ( ; lit ; )`
    const reFor = /\bfor\s*\(\s*;\s*(?:!1|false|0)\s*;/g;
    while ((m = reFor.exec(msk))) {
      out.push({ file: f, at: m.index, found: m[0] });
    }
    out.sort((a, b) => a.at - b.at);
    // dedupe (the arms cannot overlap, but the sort owns the order)
    for (let i = 1; i < out.length;) {
      if (out[i].at === out[i - 1].at) out.splice(i, 1);
      else i += 1;
    }
  }
  return out;
}

// ── [1.0.0.69] THE FOUR-PANE SWEEP + THE CROSS-LEVEL FORWARD (openai's
// P3 on the .68: the popstate pin proved ONE branch — one destination
// slug, one same-account branch, stubbed loaders). Two runs close the
// contract: (a) every one of the four alocacao-* slugs repaints on a
// same-level pop; (b) a cross-level FORWARD into an alocacao-* URL
// arms the pane BEFORE the first render can happen (a deferred
// loadLevel — the arm is in place the moment carteiraPop returns, so
// the eventual render sees the URL's pane, never the stale one).
(function () {
  const order = ['liquidez', 'setor', 'indices', 'ativo'];
  const slugs = { liquidez: 'liq', setor: 'setor',
                  indices: 'idx', ativo: 'ativo' };
  const slugUrls = {
    liquidez: '/webui/carteira/conta/1826e51756/alocacao-liquidez',
    setor: '/webui/carteira/conta/1826e51756/alocacao-setor',
    indices: '/webui/carteira/conta/1826e51756/alocacao-indices',
    ativo: '/webui/carteira/conta/1826e51756/alocacao-ativo',
  };
  let prev = 'setor';
  for (const pane of order) {
    const calls = { loadAlloc: 0 };
    const st = {
      level: { kind: 'account', id: '1826e51756' },
      view: 'alloc', allocTab: prev, allocSector: 'X',
    };
    const fx = Object.assign({}, fixtures, {
      document: { getElementById: (id) =>
        (id === 'carteira-root' ? {} : null) },
      location: { pathname: slugUrls[pane] },
      st: st,
      CART_VIEW_IDS: {
        'alocacao-liquidez': 'alloc', 'alocacao-setor': 'alloc',
        'alocacao-indices': 'alloc', 'alocacao-ativo': 'alloc',
        'positions': 'positions',
      },
      loadAlloc: () => { calls.loadAlloc += 1; },
      loadPerf: () => {},
      loadProventos: () => {},
      switchView: () => {},
      goto: () => {},
    });
    const run = runRenderer(fns, fx, 'carteiraPop', []);
    // each pane's own run carries its own verdict (the harness prints
    // one checks object per run — all four must read green)
    run.checks = {
      repaints: st.allocTab === slugs[pane] && calls.loadAlloc === 1,
      filterCleared: st.allocSector === '',
    };
    prev = slugs[pane];
    runs.push(run);
  }
})();

(function () {
  // THE CROSS-LEVEL FORWARD — the DOM sits on the USERS level, the
  // popped URL is a conta-level alocacao-indices: goto must dial the
  // account, and the pane arms the moment carteiraPop returns (the
  // deferred loadLevel never resolved — nothing rendered yet — so the
  // FIRST render sees st.allocTab === 'idx', the URL's own pane).
  const gotoCalls = [];
  let allocTabAtGotoReturn = 'not-armed';
  const st = {
    level: { kind: 'users', id: '' },
    view: 'positions', allocTab: 'setor', allocSector: 'X',
  };
  const fx = Object.assign({}, fixtures, {
    document: { getElementById: (id) =>
      (id === 'carteira-root' ? {} : null) },
    location: {
      pathname: '/webui/carteira/conta/1826e51756/alocacao-indices',
    },
    st: st,
    CART_VIEW_IDS: {
      'alocacao-liquidez': 'alloc', 'alocacao-setor': 'alloc',
      'alocacao-indices': 'alloc', 'alocacao-ativo': 'alloc',
      'positions': 'positions',
    },
    loadAlloc: () => {},
    loadPerf: () => {},
    loadProventos: () => {},
    switchView: () => {},
    // the cross-level branch's own module flag — a fixture, so the
    // silent-wrap writes land in the fixture (the write ledger only
    // flags synthesized names)
    _carteiraSilent: false,
    // the deferred loadLevel door: goto records its call and the
    // arm's own state AT GOTO TIME (the render it would start is
    // still pending — the arm below it must land before any render)
    goto: (kind, id) => {
      gotoCalls.push([kind, id]);
      allocTabAtGotoReturn = st.allocTab;
      return new Promise(() => {});   // never resolves inside the run
    },
  });
  const run = runRenderer(fns, fx, 'carteiraPop', []);
  run.checks = {
    gotoDialed: gotoCalls.length === 1
      && gotoCalls[0][0] === 'account'
      && String(gotoCalls[0][1]) === '1826e51756',
    viewArmedAtReturn: st.view === 'alloc',
    // THE OPENAI PIN: the deferred loadLevel never resolved (nothing
    // rendered), yet the pane IS armed — the FIRST render reads the
    // URL's own pane, never the stale one from before the goto
    paneArmedBeforeRender: st.allocTab === 'idx',
    // the arm lands BEFORE the goto call even dials (the .68's own
    // line order: the URL parse arms st.allocTab before the level
    // load starts — the strongest ordering: the first render could
    // never see a stale pane)
    armBeforeGoto: allocTabAtGotoReturn === 'idx',
    // the cross-level branch never clears the sector filter (the
    // level's own render owns it) — the .68 contract, documented
    sectorFilterUntouched: st.allocSector === 'X',
  };
  runs.push(run);
})();

if (PRINT_LEDGER) {
  const ledger = {};
  for (const r of runs) {
    ledger[r.fn] = ledger[r.fn] || [];
    for (const n of r.synthesized) {
      if (!ledger[r.fn].includes(n)) ledger[r.fn].push(n);
    }
    ledger[r.fn].sort();
  }
  console.log(JSON.stringify({ ledger }, null, 2));
} else {
  console.log(JSON.stringify({
    syntax, runs,
    selfTest: selfTest(),
    deadBranches: deadBranchGate(),
  }));
}
