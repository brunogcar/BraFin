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
    if (c === '/' && (RE_AFTER.has(prev) || i === 0
        || KEYWORDS.has(word || lastWord))) {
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
      if (isIdent(c)) word += c;
      else {
        // a '.' makes the previous run a PROPERTY (`a.return / 2` is
        // division, never a regex) — the keyword check reads nothing
        if (c === '.') lastWord = '';
        word = '';
      }
    } else if (word) {
      lastWord = word;
      word = '';
    }
    i += 1;
  }
  return out.join('');
}

// ── 2. the named-function extractor (brace matched, masked scan) ───────────
function extract(src, msk) {
  const out = {};
  const re = /function\s+([A-Za-z_$][\w$]*)\s*\(/g;
  let m;
  while ((m = re.exec(msk))) {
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
    out[m[1]] = {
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
  // array pattern · anything else (computed/unknown) skipped
  let t = tgt.trim();
  if (t.startsWith('...')) t = t.slice(3).trim();
  const de = /^(.+?[^=!<>])=(?![=>])/.exec(t);
  if (de) t = de[1].trim();          // a default: only the LEFT binds
  let pm = /^([A-Za-z_$][\w$]*)$/.exec(t);
  if (pm) { names.add(pm[1]); return; }
  pm = /^\{([\s\S]*)\}$/.exec(t);
  if (pm) { claimObj(pm[1], names); return; }
  pm = /^\[([\s\S]*)\]$/.exec(t);
  if (pm) { claimPattern(pm[1], names); }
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
  ['renderProventos', ['PROV'], fixtures],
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
  console.log(JSON.stringify({ syntax, runs }));
}
