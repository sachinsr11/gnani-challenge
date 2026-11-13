/* Thedu front end: hash router with three pages (landing, search, customer). No build step. */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const app = $("#app");

// ------------------------------------------------------------------ state
const store = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};
const state = {
  view: store.get("thedu.view", "roman"),   // roman | en | raw
  expand: store.get("thedu.expand", "1") === "1",
  tab: "thedu",
  customers: null,
  searches: {},        // cache: query|expand -> response
  last: null,          // last search response
  summaries: {},       // customer_id -> summary
};

// ------------------------------------------------------------------ helpers
const ICON = {
  search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  call: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2Z"/></svg>',
  sms: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  whatsapp: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M3 21l1.7-5A8.5 8.5 0 1 1 8 19.3L3 21Z"/></svg>',
  play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
  speaker: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>',
  arrow: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>',
  back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5m6 6-6-6 6-6"/></svg>',
  spell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7V5h16v2M9 19h6M12 5v14"/></svg>',
  layers: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="m5 12 5 5 9-10"/></svg>',
  sun: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
  moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/></svg>',
};
const KIND = { call_line: ["call", "Call"], sms: ["sms", "SMS"], whatsapp: ["whatsapp", "WhatsApp"] };
const HOW = {
  spelling: ["≈", "spelling"], tamil: ["=", "Tamil script"], english: ["→", "English view"],
  close: ["~", "close match"], rewrite: ["→", "via rewrite"],
};
const EXAMPLES = ["cashless approval inum varala", "sikram pannunga", "discharge summary illa", "room rent deduct", "பணம் இன்னும் வரல", "when will money be credited"];

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const escRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const toDate = ts => new Date(ts.replace(" ", "T"));
const fmtTs = ts => toDate(ts).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const fmtTime = ts => toDate(ts).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
const fmtDay = ts => toDate(ts).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short" });
const fmtSec = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const initials = n => n.split(" ").map(w => w[0]).slice(0, 2).join("");
const badge = kind => { const [k, l] = KIND[kind]; return `<span class="badge b-${k}">${ICON[k]}${l}</span>`; };
const who = it => it.kind === "call_line" ? (it.speaker === "agent" ? "Agent" : "Customer") : (it.speaker === "in" ? "Customer" : "Desk");
const textOf = it => state.view === "en" ? it.text_en : state.view === "raw" ? it.text_raw : it.text_roman;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

const WB = "[^\\p{L}\\p{M}\\p{N}]";
function highlight(text, words) {
  const safe = esc(text);
  const uniq = [...new Set((words || []).filter(w => w && w.length > 1))].sort((a, b) => b.length - a.length);
  if (!uniq.length) return safe;
  const re = new RegExp(`(^|${WB})(${uniq.map(w => escRe(esc(w))).join("|")})(?=${WB}|$)`, "giu");
  return safe.replace(re, (m, p, g) => `${p}<mark>${g}</mark>`);
}

async function api(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${r.status} ${(await r.text()).slice(0, 140)}`);
  return r.json();
}
async function customers() {
  if (!state.customers) state.customers = await api("/api/customers");
  return state.customers;
}
async function search(q, expand) {
  const key = `${q}|${expand}`;
  if (!state.searches[key]) {
    state.searches[key] = await api(`/api/search?${new URLSearchParams({ q, expand, k: 10 })}`);
  }
  return state.searches[key];
}

// ------------------------------------------------------------------ theme
function applyTheme(t) {
  if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  const dark = t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  $("#themeBtn").innerHTML = dark ? ICON.sun : ICON.moon;
}
$("#themeBtn").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  const next = dark ? "light" : "dark";
  store.set("thedu.theme", next);
  applyTheme(next);
});
applyTheme(store.get("thedu.theme", null));
addEventListener("scroll", () => $(".nav").classList.toggle("scrolled", scrollY > 8), { passive: true });

// ------------------------------------------------------------------ shared pieces
function whyText(h) {
  return (h.explain || []).slice(0, 3).map(x => {
    const [sym, label] = HOW[x.how] || ["≈", x.how];
    const target = x.how === "tamil" ? `<span class="ta">${esc(x.orig)}</span>` : esc(x.word);
    return `${esc(x.query)} ${sym} ${target} <span class="faint">(${label})</span>`;
  }).join(" · ");
}

function resultCard(h, kwIds) {
  const isCall = h.kind === "call_line";
  const missed = kwIds && !kwIds.has(h.item_id);
  const href = `#/customer/${h.customer_id}?item=${encodeURIComponent(h.item_id)}`;
  const why = whyText(h);
  const notes = [why && `<span class="why">${why}</span>`, missed && `<span class="missed">not found by keyword search</span>`].filter(Boolean).join('<span class="faint"> · </span>');
  return `
  <a class="card result" href="${href}">
    <div class="result-top">${badge(h.kind)}<span class="name">${esc(h.customer_name)}</span><span class="who">· ${who(h)}</span><span class="when">${fmtTs(h.ts)}</span></div>
    <p class="result-text ta">${highlight(textOf(h), h.matched)}</p>
    ${state.view !== "en" ? `<p class="result-en">${esc(h.text_en)}</p>` : ""}
    ${isCall || notes ? `<div class="result-foot">
      ${isCall ? `<span class="play" data-href="${href}&play=1">${ICON.play}Play from ${fmtSec(h.start_s)}</span>` : ""}
      ${notes ? `<span class="notes">${notes}</span>` : ""}
    </div>` : ""}
  </a>`;
}

function viewSeg() {
  return `<div class="seg" role="group" aria-label="Show text as">
    ${[["roman", "Roman"], ["en", "English"], ["raw", "Original"]].map(([v, l]) =>
      `<button data-view="${v}" class="${state.view === v ? "on" : ""}">${l}</button>`).join("")}
  </div>`;
}

// ------------------------------------------------------------------ landing
function renderLanding() {
  app.innerHTML = `
  <section class="wrap hero">
    <span class="pill">${ICON.check}Built on Gnani Prisma v3.0 and Timbre v3.0</span>
    <div class="spellings" aria-hidden="true">
      <span class="spell">inum</span><span class="spell-eq">·</span>
      <span class="spell">innum</span><span class="spell-eq">·</span>
      <span class="spell ta">இன்னும்</span>
    </div>
    <h1 class="display h-hero">Three spellings.<br><em>One search.</em></h1>
    <p class="lead">Customers speak Tamil on calls and type it in English letters on SMS and WhatsApp, with no fixed spelling.
      Thedu finds every message about a claim, however it was spelled, and plays the call from the exact second.</p>
    <div class="hero-cta">
      <a class="btn btn-primary" href="#/search">Try a search ${ICON.arrow}</a>
      <a class="btn btn-ghost" href="#/customers">Browse customers</a>
    </div>
    <p class="hero-note">No sign-up. Every customer, call and message here is made up.</p>
  </section>

  <section class="wrap section">
    <div class="section-head">
      <div class="eyebrow">What Thedu does</div>
      <h2 class="display h-sec">Every channel, read the way a supervisor would.</h2>
    </div>
    <div class="grid-4">
      ${feature(ICON.spell, "Any spelling", "Tanglish has no standard spelling. Thedu matches variants and Tamil script to the same word.",
        `<span class="ta">inum ≈ innum ≈ இன்னும்</span>`)}
      ${feature(ICON.layers, "Every channel", "One query searches call transcripts, SMS and WhatsApp together, grouped by customer.",
        `${badge("call_line")}${badge("sms")}${badge("whatsapp")}`)}
      ${feature(ICON.clock, "The exact second", "Gnani Prisma timestamps every call line. Click one and the recording starts right there.",
        `<span class="play">${ICON.play}Play from 0:08</span>`)}
      ${feature(ICON.speaker, "Tamil summary, aloud", "A short case summary in Tamil, read aloud by Gnani Timbre, with a Roman version underneath.",
        `<span class="muted">Timbre v3.0 · Tamil</span>`)}
    </div>
  </section>

  <section class="wrap section">
    <div class="section-head">
      <div class="eyebrow">Measured, not claimed</div>
      <h2 class="display h-sec">Better than keyword search, and honest about where it isn't.</h2>
    </div>
    <div class="grid-3">
      ${stat(72, 47, "Right answer first", "Across all 8 customers, Thedu puts the right line first far more often than plain keyword search.")}
      ${stat(94, 75, "Tanglish queries", "Queries spelled differently from the messages, like <i>inum</i> for <i>innum</i>. Right answer first.")}
      <div class="card stat">
        <div class="label">Where it loses</div>
        <p style="margin-top:14px">Plain-English queries: keyword search finds more of the right lines in the top five (94% vs 78%), because English is already spelled one way.</p>
        <p class="muted" style="font-size:13px">40 synthetic test queries, 122 lines. Full report in <code>eval/REPORT.md</code>.</p>
      </div>
    </div>
  </section>

  <section class="wrap section" id="how">
    <div class="section-head">
      <div class="eyebrow">How it works</div>
      <h2 class="display h-sec">From a phone call to one search box.</h2>
    </div>
    <div class="grid-3">
      ${step(1, "Gnani Prisma transcribes", "Stereo call recordings, agent on one channel and customer on the other. Every line gets a speaker and a timestamp.")}
      ${step(2, "Thedu normalises", "Every line and message gets Roman and English views, and a phonetic key that ignores spelling.")}
      ${step(3, "You search and listen", "One query across calls, SMS and WhatsApp. Jump to the second, or hear the Tamil summary from Gnani Timbre.")}
    </div>
  </section>`;
}

function feature(icon, title, body, foot) {
  return `<div class="card feature"><div class="feature-icon">${icon}</div><h3>${title}</h3><p>${body}</p><div class="feature-foot">${foot}</div></div>`;
}
function stat(n, base, title, body) {
  return `<div class="card stat">
    <div class="label">${title}</div>
    <div class="stat-n" style="margin-top:14px">${n}<small>%</small></div>
    <div class="bar"><span style="width:${n}%"></span></div>
    <div class="stat-vs">Plain keyword search: <b>${base}%</b></div>
    <div class="bar base"><span style="width:${base}%"></span></div>
    <p>${body}</p>
  </div>`;
}
function step(n, title, body) {
  return `<div class="card step"><div class="step-n">${n}</div><h3>${title}</h3><p>${body}</p></div>`;
}

// ------------------------------------------------------------------ search page
function renderSearchShell(q) {
  app.innerHTML = `
  <section class="wrap narrow page-head">
    <h1 class="display h-page">Search the desk</h1>
    <p class="lead">Type the way customers do: Tanglish in any spelling, Tamil script, English, or a mix.</p>
  </section>
  <section class="wrap narrow">
    <form class="searchbox" id="searchForm" role="search">
      <label class="search-field">${ICON.search}<span class="sr">Search</span>
        <input id="q" class="ta" autocomplete="off" spellcheck="false" placeholder="cashless approval inum varala" value="${esc(q)}">
      </label>
      <button class="btn btn-primary">Search</button>
    </form>
    <div class="examples"><span>Try</span>${EXAMPLES.map(x => `<a class="chip ta" href="#/search?q=${encodeURIComponent(x)}">${esc(x)}</a>`).join("")}</div>
    <div class="controls">
      ${viewSeg()}
      <label class="check" title="An LLM rewrites your query into English and Tanglish, so an English question can find a Tamil line.">
        <input type="checkbox" id="expand" ${state.expand ? "checked" : ""}> Also search an LLM rewrite of my query
      </label>
    </div>
    <div id="results"></div>
  </section>`;
  $("#searchForm").addEventListener("submit", e => {
    e.preventDefault();
    const v = $("#q").value.trim();
    if (v) location.hash = `#/search?q=${encodeURIComponent(v)}`;
  });
  $("#expand").addEventListener("change", e => {
    state.expand = e.target.checked;
    store.set("thedu.expand", state.expand ? "1" : "0");
    const v = $("#q").value.trim();
    if (v) runSearch(v);
  });
}

async function renderSearch(q) {
  renderSearchShell(q);
  if (q) return runSearch(q);
  $("#q").focus();
  renderCustomerGrid($("#results"), "Or open a customer");
}

async function runSearch(q) {
  const box = $("#results");
  box.innerHTML = `<div class="results-head"><div class="count muted">Searching…</div></div>
    <div class="list">${[0, 1, 2].map(() => `<div class="card result"><div class="ph" style="width:35%"></div><div class="ph" style="width:85%;margin-top:14px"></div><div class="ph" style="width:60%;margin-top:10px"></div></div>`).join("")}</div>`;
  const t0 = performance.now();
  let d;
  try { d = await search(q, state.expand); }
  catch (e) { box.innerHTML = `<div class="notice warn">Search failed: ${esc(e.message)}</div>`; return; }
  if ($("#q")?.value.trim() !== q) return; // a newer search replaced this one
  state.last = d;
  state.lastMs = Math.round(performance.now() - t0);
  renderResults();
}

function renderResults() {
  const d = state.last, box = $("#results");
  if (!d || !box) return;
  const kwIds = new Set(d.keyword_results.map(h => h.item_id));
  const n = k => d.results.filter(h => h.kind === k).length;
  const parts = [[n("call_line"), "call line"], [n("sms"), "SMS"], [n("whatsapp"), "WhatsApp"]]
    .filter(([c]) => c).map(([c, l]) => l === "call line" ? plural(c, l) : `${c} ${l}`);
  const missed = d.results.filter(h => !kwIds.has(h.item_id)).length;
  const list = state.tab === "thedu" ? d.results : d.keyword_results;
  box.innerHTML = `
    <div class="results-head">
      <div class="count"><b>${plural(d.results.length, "result")}</b> <span class="muted">· ${parts.join(" · ")}</span></div>
      <div class="tabs" role="tablist">
        <button data-tab="thedu" class="${state.tab === "thedu" ? "on" : ""}">Thedu<span class="n">${d.results.length}</span></button>
        <button data-tab="keyword" class="${state.tab === "keyword" ? "on" : ""}">Keyword search<span class="n">${d.keyword_results.length}</span></button>
      </div>
    </div>
    ${d.expansions.length ? `<div class="rewrite">Also searched the rewrite ${d.expansions.map(e => `<i class="ta">“${esc(e)}”</i>`).join(" and ")}</div>` : ""}
    ${state.tab === "thedu"
      ? (missed ? `<div class="notice"><b>${missed} of these ${d.results.length}</b> would be missed by plain keyword search.</div>` : "")
      : `<div class="notice">Plain keyword search (BM25 on the raw text, exact words), the way a typical CRM searches. Shown for comparison.</div>`}
    <div class="list">${list.map(h => resultCard(h, state.tab === "thedu" ? kwIds : null)).join("")
      || `<div class="card empty">${state.tab === "thedu" ? "No matches. Try another spelling, or tick the LLM rewrite." : "Keyword search found nothing for this query."}</div>`}</div>`;
}

async function renderCustomerGrid(el, title) {
  el.innerHTML = `<div class="results-head"><div class="count"><b>${title}</b></div></div><div class="list grid-2" id="custGrid"></div>`;
  let cs;
  try { cs = await customers(); } catch (e) { el.innerHTML = `<div class="notice warn">Couldn't load customers: ${esc(e.message)}</div>`; return; }
  $("#custGrid", el).innerHTML = cs.map(c => `
    <a class="card cust" href="#/customer/${c.customer_id}">
      <div class="cust-top"><div class="avatar">${esc(initials(c.name))}</div>
        <div style="min-width:0"><div class="cust-name">${esc(c.name)}</div><div class="cust-meta">${esc(c.claim_id)} · ${esc(c.hospital)}</div></div></div>
      <div class="cust-issue">${esc(c.issue)}</div>
      <div class="cust-counts">${plural(c.calls, "call")} · ${c.sms} SMS · ${c.whatsapp} WhatsApp</div>
    </a>`).join("");
}

function renderCustomers() {
  app.innerHTML = `
  <section class="wrap narrow page-head">
    <h1 class="display h-page">Customers</h1>
    <p class="lead">Eight synthetic claims cases at a fictional insurer. Open one to see every call and message in order.</p>
  </section>
  <section class="wrap narrow" id="custSection"></section>`;
  renderCustomerGrid($("#custSection"), "All customers");
}

// ------------------------------------------------------------------ customer page
async function renderCustomer(cid, focus, autoplay) {
  app.innerHTML = `<section class="wrap narrow" style="padding-top:40px"><div class="ph" style="width:120px"></div><div class="ph" style="width:50%;height:40px;margin-top:28px"></div><div class="ph" style="width:70%;margin-top:16px"></div></section>`;
  let d;
  try { d = await api(`/api/timeline/${encodeURIComponent(cid)}`); }
  catch (e) { app.innerHTML = `<section class="wrap narrow" style="padding-top:40px"><div class="notice warn">Couldn't load this customer: ${esc(e.message)}</div></section>`; return; }
  const c = d.customer;
  const counts = { call_line: 0, sms: 0, whatsapp: 0 };
  d.items.forEach(it => counts[it.kind]++);
  const talk = d.calls.reduce((a, x) => a + x.duration, 0);
  const last = d.items.length ? d.items[d.items.length - 1].ts : null;
  const fromSearch = state.last && state.last.results.some(h => h.customer_id === cid);
  const matched = fromSearch ? [...new Set(state.last.results.flatMap(h => h.matched))] : [];

  app.innerHTML = `
  <section class="wrap narrow" style="padding-top:32px">
    <a class="back" href="${fromSearch ? `#/search?q=${encodeURIComponent(state.last.query)}` : "#/customers"}">${ICON.back}${fromSearch ? "Back to results" : "All customers"}</a>
    <div class="cust-head">
      <div class="avatar lg">${esc(initials(c.name))}</div>
      <div style="min-width:0">
        <h1 class="display h-page" style="font-size:clamp(32px,4.4vw,48px)">${esc(c.name)}</h1>
        <div class="meta">${esc(c.claim_id)} · ${esc(c.policy)} · ${esc(c.hospital)} · ${esc(c.phone)}</div>
      </div>
    </div>
    <div class="card issue">${esc(c.issue)}</div>

    <div class="grid-3" style="margin-top:16px">
      <div class="card kpi"><div class="label">Calls</div><div class="kpi-n mono">${d.calls.length}</div><p>${fmtSec(talk)} of talk · ${plural(counts.call_line, "line")}</p></div>
      <div class="card kpi"><div class="label">Messages</div><div class="kpi-n mono">${counts.sms + counts.whatsapp}</div><p>${counts.sms} SMS · ${counts.whatsapp} WhatsApp</p></div>
      <div class="card kpi"><div class="label">Last contact</div><div class="kpi-n" style="font-size:30px;margin-top:14px">${last ? toDate(last).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "–"}</div><p>${last ? fmtTime(last) : ""}</p></div>
    </div>

    <div class="card summary" style="margin-top:16px">
      <div class="summary-row">
        <div class="grow"><h3>Case summary in Tamil</h3><p id="sumStatus">Written by an LLM from this timeline, read aloud by Gnani Timbre v3.0.</p></div>
        <button class="btn btn-accent btn-sm" id="sumBtn">${ICON.speaker}<span>Listen</span></button>
      </div>
      <div id="sumBox"></div>
    </div>

    ${addCardHtml(cid)}

    <div class="card tl-card" style="margin-top:16px">
      <div class="tl-head"><h3>Everything, in order</h3>${viewSeg()}</div>
      <div id="timeline">${timelineHtml(d, matched, focus)}</div>
    </div>
  </section>`;

  $("#sumBtn").addEventListener("click", () => playSummary(cid));
  if (state.summaries[cid]) showSummary(cid, false);
  wireAudio();
  app._timeline = { d, matched, focus };
  wireAddCard(cid);

  if (focus) {
    const el = document.getElementById(focus.startsWith("call-") ? focus : `it-${focus}`);
    if (el) {
      setTimeout(() => {
        const y = el.getBoundingClientRect().top + scrollY - innerHeight / 3;
        scrollTo({ top: Math.max(0, y) });
      }, 30);
      if (autoplay && el.dataset.call) seek(el.dataset.call, parseFloat(el.dataset.start));
    }
  }
}

function timelineHtml(d, matched, focus) {
  const calls = Object.fromEntries(d.calls.map(x => [x.call_id, x]));
  let html = "", day = null, open = null;
  const close = () => { if (open) { html += `</div></div>`; open = null; } };
  for (const it of d.items) {
    const dk = it.ts.slice(0, 10);
    if (dk !== day) { close(); day = dk; html += `<div class="day">${fmtDay(it.ts)}</div>`; }
    if (it.kind === "call_line") {
      if (open !== it.call_id) {
        close();
        const call = calls[it.call_id];
        open = it.call_id;
        html += `<div class="call" id="call-${it.call_id}"><div class="call-head">
          <div class="call-title">${badge("call_line")}<span>${fmtTime(call.started_at)}</span><span class="t">· ${fmtSec(call.duration)}</span>${call.source === "upload" ? `<span class="added">Uploaded${call.speakers === "diarised" ? " · speaker labels estimated" : ""}</span>` : ""}</div>
          <audio id="audio-${it.call_id}" data-call="${it.call_id}" src="/audio/${call.audio_file}" controls preload="metadata"></audio>
        </div><div class="call-lines">`;
      }
      html += `
        <div class="line ${focus === it.item_id ? "focus" : ""}" id="it-${it.item_id}" data-call="${it.call_id}" data-start="${it.start_s}" data-end="${it.end_s}">
          <div class="line-who ${it.speaker}">${who(it)}<span class="ts mono">${fmtSec(it.start_s)}</span></div>
          <div><div class="line-text ta">${highlight(textOf(it), matched)}</div>${state.view !== "en" ? `<div class="line-en">${esc(it.text_en)}</div>` : ""}</div>
        </div>`;
    } else {
      close();
      const out = it.speaker === "out";
      html += `<div class="msg ${out ? "out" : "in"}" id="it-${it.item_id}">
        <div class="bubble ${focus === it.item_id ? "focus" : ""}">
          <div class="bubble-top">${badge(it.kind)}<span>${who(it)}</span>${it.source === "upload" ? `<span class="added">Added</span>` : ""}<span class="t">${fmtTime(it.ts)}</span></div>
          <div class="bubble-text ta">${highlight(textOf(it), matched)}</div>
          ${state.view !== "en" ? `<div class="bubble-en">${esc(it.text_en)}</div>` : ""}
        </div></div>`;
    }
  }
  close();
  return html;
}

function wireAudio() {
  $$("audio[data-call]").forEach(a => {
    a.addEventListener("timeupdate", () => {
      const t = a.currentTime;
      $$(`.line[data-call="${a.dataset.call}"]`).forEach(el =>
        el.classList.toggle("playing", !a.paused && t >= +el.dataset.start && t < +el.dataset.end + 0.3));
    });
    a.addEventListener("pause", () => $$(`.line[data-call="${a.dataset.call}"]`).forEach(el => el.classList.remove("playing")));
    a.addEventListener("play", () => $$("audio").forEach(o => o !== a && o.pause()));
  });
}

function seek(callId, start) {
  const a = document.getElementById(`audio-${callId}`);
  if (!a) return;
  const go = () => { a.currentTime = Math.max(0, start - 0.15); a.play().catch(() => {}); };
  a.readyState >= 1 ? go() : a.addEventListener("loadedmetadata", go, { once: true });
}

function showSummary(cid, play) {
  const s = state.summaries[cid];
  if (!s || !$("#sumBox")) return;
  $("#sumBox").innerHTML = `<div class="summary-text"><div class="ta">${esc(s.summary)}</div><div class="rom">${esc(s.summary_roman)}</div>
    <audio id="sumAudio" controls src="/api/summary/${encodeURIComponent(cid)}/audio"></audio></div>`;
  $("#sumStatus").textContent = "Gnani Timbre v3.0 · voice Kalpana";
  $("#sumAudio").addEventListener("play", () => $$("audio[data-call]").forEach(o => o.pause()));
  if (play) $("#sumAudio").play().catch(() => {});
}

async function playSummary(cid) {
  if (state.summaries[cid]) return showSummary(cid, true);
  const btn = $("#sumBtn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spin"></span><span>Preparing</span>`;
  $("#sumStatus").textContent = "Writing the summary and voicing it. This takes a few seconds the first time.";
  try {
    state.summaries[cid] = await api(`/api/summary/${encodeURIComponent(cid)}`);
    showSummary(cid, true);
  } catch (e) {
    if ($("#sumStatus")) $("#sumStatus").textContent = `Couldn't make the summary: ${e.message}`;
  } finally {
    if ($("#sumBtn")) { $("#sumBtn").disabled = false; $("#sumBtn").innerHTML = `${ICON.speaker}<span>Listen</span>`; }
  }
}

// ------------------------------------------------------------------ adding data live
const SAMPLE_CALL = { customer: "C01", url: "/static/samples/sample-call-C01.wav", name: "sample-call-C01.wav" };
const STEPS = [["upload", "Uploading"], ["transcribing", "Transcribing with Gnani Prisma v3.0 (usually 20–40 s)"], ["translating", "Adding Roman and English views"], ["done", "Added to the timeline"]];

const nowLocal = () => { const d = new Date(); d.setSeconds(0, 0); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); };

function addCardHtml(cid) {
  const sample = cid === SAMPLE_CALL.customer
    ? `<button type="button" class="linkbtn" id="useSample">Use the sample call</button> (a 39-second follow-up voiced by Gnani Timbre)`
    : `No recording to hand? <a class="linkbtn" href="#/customer/${SAMPLE_CALL.customer}">Murugan Selvaraj's page</a> has a sample call.`;
  return `
  <div class="card add" style="margin-top:16px">
    <div class="add-row">
      <div class="grow"><h3>Add to this timeline</h3><p>New calls and messages are searchable as soon as they're added.</p></div>
      <div class="seg" role="tablist">
        <button data-add="call">Upload a call</button>
        <button data-add="msg">Add a message</button>
      </div>
    </div>
    <div class="add-panel" id="addCall" hidden>
      <label class="drop" id="drop">
        <input type="file" id="callFile" accept=".wav,.mp3,.ogg,.flac,audio/*">
        <b id="dropText">Choose a recording</b>
        <span class="muted">WAV, MP3, OGG or FLAC · up to 10 MB and 15 minutes · stereo (agent left, customer right) or mono</span>
      </label>
      <div class="add-fields">
        <label class="field">Call started<input type="datetime-local" id="callWhen" value="${nowLocal()}"></label>
        <button class="btn btn-primary btn-sm" id="callGo" disabled>Transcribe and add</button>
      </div>
      <p class="hint">${sample}<br>Use made-up calls only. Recordings are sent to Gnani for transcription.</p>
      <ol class="steps" id="callSteps" hidden></ol>
      <div class="notice warn" id="callErr" hidden></div>
    </div>
    <div class="add-panel" id="addMsg" hidden>
      <div class="add-fields">
        <label class="field">Channel<select id="msgChannel"><option value="whatsapp">WhatsApp</option><option value="sms">SMS</option></select></label>
        <label class="field">From<select id="msgDir"><option value="in">Customer</option><option value="out">Desk</option></select></label>
        <label class="field">Sent<input type="datetime-local" id="msgWhen" value="${nowLocal()}"></label>
      </div>
      <label class="field" style="margin-top:12px">Message<textarea id="msgText" rows="3" maxlength="1000" class="ta" placeholder="Final bill innum varala, sikram anupunga"></textarea></label>
      <div class="add-fields" style="margin-top:12px"><button class="btn btn-primary btn-sm" id="msgGo">Add message</button><span class="muted" id="msgStatus" style="font-size:13px"></span></div>
      <div class="notice warn" id="msgErr" hidden></div>
    </div>
  </div>`;
}

function wireAddCard(cid) {
  const card = $(".add");
  if (!card) return;
  let file = null;
  $$("[data-add]", card).forEach(b => b.addEventListener("click", () => {
    const which = b.dataset.add, open = !b.classList.contains("on");
    $$("[data-add]", card).forEach(x => x.classList.toggle("on", open && x === b));
    $("#addCall").hidden = !(open && which === "call");
    $("#addMsg").hidden = !(open && which === "msg");
  }));
  const pick = f => {
    file = f || null;
    $("#dropText").textContent = file ? `${file.name} · ${(file.size / 1048576).toFixed(1)} MB` : "Choose a recording";
    $("#callGo").disabled = !file;
    $("#callErr").hidden = true;
  };
  $("#callFile").addEventListener("change", e => pick(e.target.files[0]));
  const drop = $("#drop");
  ["dragover", "dragenter"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, () => drop.classList.remove("over")));
  drop.addEventListener("drop", e => { e.preventDefault(); pick(e.dataTransfer.files[0]); });
  $("#useSample")?.addEventListener("click", async () => {
    try {
      const blob = await (await fetch(SAMPLE_CALL.url)).blob();
      pick(new File([blob], SAMPLE_CALL.name, { type: "audio/wav" }));
    } catch (e) { showErr("#callErr", `Couldn't load the sample call: ${e.message}`); }
  });
  $("#callGo").addEventListener("click", () => file && uploadCall(cid, file));
  $("#msgGo").addEventListener("click", () => addMessage(cid));
}

function showErr(sel, msg) { const el = $(sel); if (el) { el.textContent = msg; el.hidden = false; } }

async function errorText(r) {
  try {
    const j = await r.json();
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map(d => d.msg).join("; ");
  } catch { /* not JSON */ }
  return `Request failed (${r.status}).`;
}

function renderSteps(current, failed = false) {
  const el = $("#callSteps");
  if (!el) return;
  const idx = STEPS.findIndex(([k]) => k === current);
  el.hidden = false;
  el.innerHTML = STEPS.map(([k, label], i) => {
    const cls = i < idx || current === "done" ? "done" : i === idx ? (failed ? "fail" : "now") : "";
    const mark = cls === "done" ? ICON.check : cls === "fail" ? "!" : String(i + 1);
    return `<li class="${cls}"><span class="mk">${mark}</span>${label}</li>`;
  }).join("");
}

function invalidate(cid) {
  state.searches = {};
  state.customers = null;
  delete state.summaries[cid];
}

async function uploadCall(cid, file) {
  $("#callGo").disabled = true;
  $("#callErr").hidden = true;
  renderSteps("upload");
  const fd = new FormData();
  fd.append("file", file);
  if ($("#callWhen").value) fd.append("started_at", $("#callWhen").value);
  let job;
  try {
    const r = await fetch(`/api/customers/${encodeURIComponent(cid)}/calls`, { method: "POST", body: fd });
    if (!r.ok) throw new Error(await errorText(r));
    job = await r.json();
  } catch (e) {
    renderSteps("upload", true); showErr("#callErr", e.message); $("#callGo").disabled = false; return;
  }
  // Poll our own job endpoint until Prisma finishes.
  while (true) {
    renderSteps(job.status === "queued" ? "transcribing" : job.status, job.status === "error");
    if (job.status === "done" || job.status === "error") break;
    await new Promise(res => setTimeout(res, 1500));
    try { job = await api(`/api/jobs/${job.job_id}`); } catch (e) { showErr("#callErr", e.message); return; }
    if (!$("#callSteps")) return; // user left the page; the job carries on server side
  }
  if (job.status === "error") { showErr("#callErr", `Transcription failed: ${job.error}`); $("#callGo").disabled = false; return; }
  invalidate(cid);
  refreshDemo();
  if (location.hash.split("?")[0] === `#/customer/${cid}`) renderCustomer(cid, `call-${job.call_id}`, false);
}

async function addMessage(cid) {
  const text = $("#msgText").value.trim();
  if (!text) { showErr("#msgErr", "Type a message first."); return; }
  $("#msgErr").hidden = true;
  $("#msgGo").disabled = true;
  $("#msgStatus").textContent = "Adding…";
  try {
    const r = await fetch(`/api/customers/${encodeURIComponent(cid)}/messages`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel: $("#msgChannel").value, direction: $("#msgDir").value, text, ts: $("#msgWhen").value || null }),
    });
    if (!r.ok) throw new Error(await errorText(r));
    const row = await r.json();
    invalidate(cid);
    refreshDemo();
    renderCustomer(cid, row.item_id, false);
  } catch (e) {
    showErr("#msgErr", e.message);
    if ($("#msgGo")) { $("#msgGo").disabled = false; $("#msgStatus").textContent = ""; }
  }
}

// Footer link to remove everything added through the app (asks once before deleting).
async function refreshDemo() {
  const btn = $("#resetBtn");
  try { const d = await api("/api/demo"); btn.hidden = !d.uploads; btn.dataset.n = d.uploads; } catch { btn.hidden = true; }
}
$("#resetBtn").addEventListener("click", async () => {
  const btn = $("#resetBtn");
  if (!btn.dataset.armed) {
    btn.dataset.armed = "1";
    btn.textContent = `Remove the ${btn.dataset.n} added item(s)? Click again to confirm`;
    setTimeout(() => { delete btn.dataset.armed; btn.textContent = "Reset demo data"; }, 5000);
    return;
  }
  delete btn.dataset.armed;
  try {
    const r = await fetch("/api/demo/reset", { method: "POST" });
    if (!r.ok) throw new Error(await errorText(r));
    state.searches = {}; state.customers = null; state.summaries = {}; state.last = null;
    btn.textContent = "Reset demo data";
    refreshDemo();
    route();
  } catch (e) { btn.textContent = e.message; }
});

// ------------------------------------------------------------------ events & router
document.addEventListener("click", e => {
  const t = e.target;
  const view = t.closest("[data-view]");
  if (view) {
    state.view = view.dataset.view;
    store.set("thedu.view", state.view);
    $$("[data-view]").forEach(b => b.classList.toggle("on", b.dataset.view === state.view));
    if ($("#results") && state.last && location.hash.startsWith("#/search")) renderResults();
    if (app._timeline && $("#timeline")) {
      const { d, matched, focus } = app._timeline;
      $("#timeline").innerHTML = timelineHtml(d, matched, focus);
      wireAudio();
    }
    return;
  }
  const tab = t.closest("[data-tab]");
  if (tab) { state.tab = tab.dataset.tab; renderResults(); return; }
  const play = t.closest(".play[data-href]");
  if (play) { e.preventDefault(); location.hash = play.dataset.href; return; }
  const line = t.closest(".line[data-call]");
  if (line) {
    $$(".line.focus").forEach(x => x.classList.remove("focus"));
    seek(line.dataset.call, parseFloat(line.dataset.start));
    return;
  }
  const scrollLink = t.closest("[data-scroll]");
  if (scrollLink) {
    e.preventDefault();
    const go = () => document.getElementById(scrollLink.dataset.scroll)?.scrollIntoView();
    if (!location.hash || location.hash === "#/") go(); else { location.hash = "#/"; setTimeout(go, 60); }
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) {
    e.preventDefault();
    if ($("#q")) { $("#q").focus(); $("#q").select(); } else location.hash = "#/search";
  }
});

function route() {
  $$("audio").forEach(a => a.pause());
  app._timeline = null;
  const h = location.hash.slice(1) || "/";
  const [path, qs] = h.split("?");
  const params = new URLSearchParams(qs || "");
  const parts = path.split("/").filter(Boolean);
  $$("[data-nav]").forEach(a => a.classList.toggle("on",
    (a.dataset.nav === "search" && parts[0] === "search") || (a.dataset.nav === "customers" && ["customers", "customer"].includes(parts[0]))));
  scrollTo({ top: 0 });
  if (parts[0] === "search") { state.tab = "thedu"; renderSearch(params.get("q") || ""); }
  else if (parts[0] === "customers") renderCustomers();
  else if (parts[0] === "customer" && parts[1]) renderCustomer(parts[1], params.get("item"), params.get("play") === "1");
  else renderLanding();
}
addEventListener("hashchange", route);
route();
refreshDemo();
