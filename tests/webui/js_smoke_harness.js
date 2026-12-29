// tests/webui/js_smoke_harness.js — [1.0.0.51] THE RENDERER SMOKE GATE.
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
//   2. THE RENDERER RUN — the carteira page's live-family renderers
//      are EXTRACTED from the module and called with REAL fixtures
//      (the healthy mensal/anual shapes + the intradiário payload +
//      the no_data state): every run must complete without throwing.
//   3. THE FREE-VARIABLE LEDGER — the extracted function runs inside
//      `with (fixtures) { with (magic) { … } }`: `magic` is a Proxy
//      that synthesizes a stub for ANY name the function resolves and
//      RECORDS it. The renderer's free names are its real closure
//      contract (st, $, esc, kpiCardsHtml, …) — the pin keeps the
//      golden set, so a future mispaste (a `which` that belongs to a
//      SIBLING function's scope) appears in the ledger as a NEW name
//      and the gate fails naming it — the exact 50 class, owned.
//
// Usage: node tests/webui/js_smoke_harness.js <repo_root> [--print-ledger]

'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(process.argv[2] || '.');
const PRINT_LEDGER = process.argv.includes('--print-ledger');
const MODULES_DIR = path.join(ROOT, 'webui', 'static', 'js', 'modules');
// an optional third argument overrides the carteira module (the
// mispaste-regression pin drives a doctored COPY through the same
// gate and asserts the ledger names the free variable)
const CARTEIRA = process.argv[3]
  ? path.resolve(process.argv[3])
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

// ── the string/comment mask (brace matching over safe text) ────────────────
function mask(src) {
  const out = src.split('');
  let i = 0;
  let mode = null;
  const n = src.length;
  while (i < n) {
    const c = src[i];
    if (mode === 'line') {
      if (c === '\n') mode = null;
      else out[i] = ' ';
    } else if (mode === 'block') {
      if (c === '*' && src[i + 1] === '/') {
        out[i + 1] = ' ';
        mode = null;
        i += 2;
        continue;
      }
      if (c !== '\n') out[i] = ' ';
    } else if (mode) {
      if (c === '\\') {
        out[i] = ' ';
        if (i + 1 < n) out[i + 1] = ' ';
        i += 2;
        continue;
      }
      if (c === mode) mode = null;
      else if (c !== '\n') out[i] = ' ';
    } else if (c === '/' && src[i + 1] === '/') {
      mode = 'line';
      out[i] = ' ';
      out[i + 1] = ' ';
      i += 2;
      continue;
    } else if (c === '/' && src[i + 1] === '*') {
      mode = 'block';
      out[i] = ' ';
      out[i + 1] = ' ';
      i += 2;
      continue;
    } else if (c === "'" || c === '"' || c === '`') {
      mode = c;
      out[i] = ' ';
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
  const names = new Set(params);
  const re = /(?:^|[^\w$.])(?:var|let|const|function)\s+([A-Za-z_$][\w$]*)/g;
  let m;
  while ((m = re.exec(body))) names.add(m[1]);
  return names;
}

function runRenderer(fns, fixtures, fnName, argExprs) {
  const label = argExprs.join(',');
  const fn = fns[fnName];
  if (!fn) {
    return { fn: fnName, label, error: 'function not found', synthesized: [] };
  }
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
  return { fn: fnName, label, error, synthesized: synth.slice().sort() };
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
  };
}

// ── main ───────────────────────────────────────────────────────────────────
const syntax = syntaxGate();
const carteiraSrc = fs.readFileSync(CARTEIRA, 'utf8');
const fns = extract(carteiraSrc, mask(carteiraSrc));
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
