// The page never filters or slices data itself: every change asks the server.
//   GET /cities                                  -> ["Bengaluru", ...]   (city chips)
//   GET /jobs?city=&q=&page=&per_page=           -> one page of jobs + X-Total-* headers
const API_BASE = ""; // same origin: the server that serves this page also serves the API
const PER_PAGE = 12;
const SEARCH_DELAY_MS = 300;

const $ = (id) => document.getElementById(id);
const searchInput = $("q"), chipsEl = $("cities"), listEl = $("list"), countEl = $("count"),
  stateEl = $("state"), pagerEl = $("pager"), resultsHead = $("results-head");

const state = { q: "", city: "", page: 1 };
let inFlight = null; // AbortController of the current /jobs request

const dayFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const PIN = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5a4.75 4.75 0 0 0-4.75 4.75c0 3.4 4.1 7.7 4.27 7.88a.67.67 0 0 0 .96 0c.17-.18 4.27-4.48 4.27-7.88A4.75 4.75 0 0 0 8 1.5Zm0 6.5a1.75 1.75 0 1 1 0-3.5 1.75 1.75 0 0 1 0 3.5Z"/></svg>';
const CHEVRON_LEFT = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10.03 3.47a.75.75 0 0 1 0 1.06L6.56 8l3.47 3.47a.75.75 0 1 1-1.06 1.06l-4-4a.75.75 0 0 1 0-1.06l4-4a.75.75 0 0 1 1.06 0Z"/></svg>';
const CHEVRON_RIGHT = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5.97 3.47a.75.75 0 0 1 1.06 0l4 4a.75.75 0 0 1 0 1.06l-4 4a.75.75 0 0 1-1.06-1.06L9.44 8 5.97 4.53a.75.75 0 0 1 0-1.06Z"/></svg>';

// Job data goes into innerHTML, so every value is escaped.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const plural = (n) => (n === 1 ? "1 job" : `${n} jobs`);

/**
 * Debounce: returns a wrapped fn that only runs after `wait` ms of silence.
 * Every new call cancels the pending one, so typing "analyst" (7 keystrokes)
 * triggers ONE request, 300 ms after the last key.
 * `.flush()` runs the pending call immediately (used for the Enter key).
 */
function debounce(fn, wait) {
  let timer = null;
  let lastArgs = [];
  const debounced = (...args) => {
    lastArgs = args;
    clearTimeout(timer);
    timer = setTimeout(() => { timer = null; fn(...lastArgs); }, wait);
  };
  debounced.flush = () => {
    if (timer === null) return;
    clearTimeout(timer);
    timer = null;
    fn(...lastArgs);
  };
  return debounced;
}

async function getJSON(path, signal) {
  const res = await fetch(API_BASE + path, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return { data: await res.json(), headers: res.headers };
}

/* ---------- city chips ---------- */

function renderChips(cities) {
  const all = [{ value: "", label: "All cities" }, ...cities.map((c) => ({ value: c, label: c }))];
  chipsEl.innerHTML = all
    .map((c) => `<button type="button" class="chip" data-city="${esc(c.value)}" aria-pressed="${c.value === state.city}">${esc(c.label)}</button>`)
    .join("");
}

function markChip(city) {
  for (const c of chipsEl.children) c.setAttribute("aria-pressed", String(c.dataset.city === city));
}

chipsEl.addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  state.city = chip.dataset.city;
  state.page = 1; // a new filter always starts from page 1
  markChip(state.city);
  loadJobs();
});

/* ---------- search box (debounced) ---------- */

const runSearch = debounce((value) => {
  const q = value.trim();
  if (q === state.q) return; // e.g. only a trailing space was added: nothing new to ask the server
  state.q = q;
  state.page = 1;
  loadJobs();
}, SEARCH_DELAY_MS);

searchInput.addEventListener("input", () => runSearch(searchInput.value));
searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") runSearch.flush(); // Enter = search now, don't wait
});

/* ---------- pagination ---------- */

/** Page numbers to show, with "…" for gaps: 1 … 4 5 6 … 18. A gap of one page shows that page instead. */
function pageList(current, total) {
  const wanted = [...new Set([1, current - 1, current, current + 1, total])]
    .filter((p) => p >= 1 && p <= total)
    .sort((a, b) => a - b);
  const out = [];
  wanted.forEach((p, i) => {
    const prev = wanted[i - 1];
    if (i > 0 && p - prev === 2) out.push(prev + 1);
    else if (i > 0 && p - prev > 2) out.push("…");
    out.push(p);
  });
  return out;
}

function renderPager(page, totalPages) {
  if (totalPages <= 1) {
    pagerEl.hidden = true;
    pagerEl.innerHTML = "";
    return;
  }
  const numbers = pageList(page, totalPages)
    .map((p) => p === "…"
      ? '<li><span class="gap" aria-hidden="true">…</span></li>'
      : `<li><button type="button" class="page" data-page="${p}" ${p === page ? 'aria-current="page"' : ""} aria-label="Page ${p}">${p}</button></li>`)
    .join("");
  pagerEl.innerHTML = `
    <button type="button" class="step" data-page="${page - 1}" ${page === 1 ? "disabled" : ""} aria-label="Previous page">${CHEVRON_LEFT}<span>Previous</span></button>
    <ol class="pages">${numbers}</ol>
    <span class="page-status">Page ${page} of ${totalPages}</span>
    <button type="button" class="step" data-page="${page + 1}" ${page === totalPages ? "disabled" : ""} aria-label="Next page"><span>Next</span>${CHEVRON_RIGHT}</button>`;
  pagerEl.hidden = false;
}

pagerEl.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-page]");
  if (!btn || btn.disabled) return;
  const page = Number(btn.dataset.page);
  if (page === state.page) return;
  state.page = page;
  loadJobs({ scrollToTop: true });
});

/* ---------- jobs ---------- */

function skeletons(n = 6) {
  const one = `<li class="card skeleton" aria-hidden="true">
    <div class="card-head"><div class="logo"></div>
      <div class="card-title"><div class="bar" style="width:70%"></div><div class="bar" style="width:40%;margin-top:8px"></div></div></div>
    <div class="tags"><div class="bar" style="width:45%"></div></div></li>`;
  return one.repeat(n);
}

function jobCard(j) {
  const date = j.posted_on ? dayFmt.format(new Date(`${j.posted_on}T00:00:00Z`)) : "";
  return `<li class="card">
    <div class="card-head">
      <div class="logo" aria-hidden="true">${esc(j.company.charAt(0))}</div>
      <div class="card-title">
        <h2>${esc(j.title)}</h2>
        <p class="company">${esc(j.company)}</p>
      </div>
      ${date ? `<time class="date" datetime="${esc(j.posted_on)}">${esc(date)}</time>` : ""}
    </div>
    <div class="tags">
      <span class="tag">${PIN}${esc(j.city)}</span>
      <span class="tag">${esc(j.experience)}</span>
    </div>
  </li>`;
}

function showState(html) {
  stateEl.innerHTML = html;
  stateEl.hidden = !html;
}

function countText(total, page, shown) {
  const where = state.city ? ` in ${state.city}` : "";
  if (total <= PER_PAGE) return `${plural(total)}${where}`;
  const from = (page - 1) * PER_PAGE + 1;
  return `${from}–${from + shown - 1} of ${total} jobs${where}`;
}

async function loadJobs({ scrollToTop = false } = {}) {
  syncUrl();
  inFlight?.abort(); // a newer request replaces an older one, so results never arrive out of order
  inFlight = new AbortController();
  const { signal } = inFlight;

  listEl.setAttribute("aria-busy", "true");
  if (!listEl.children.length) listEl.innerHTML = skeletons();

  const params = new URLSearchParams({ page: state.page, per_page: PER_PAGE });
  if (state.city) params.set("city", state.city);
  if (state.q) params.set("q", state.q);

  try {
    const { data: jobs, headers } = await getJSON(`/jobs?${params}`, signal);
    const total = Number(headers.get("X-Total-Count")) || 0;
    const totalPages = Number(headers.get("X-Total-Pages")) || 1;

    // e.g. a shared link with ?page=40 after the data shrank: jump to the last real page
    if (!jobs.length && total > 0 && state.page > totalPages) {
      state.page = totalPages;
      return loadJobs({ scrollToTop });
    }

    listEl.innerHTML = jobs.map(jobCard).join("");
    countEl.textContent = countText(total, state.page, jobs.length);
    renderPager(state.page, totalPages);

    if (jobs.length) {
      showState("");
    } else {
      const what = state.q ? `“${esc(state.q)}”` : "this filter";
      const where = state.city ? ` in ${esc(state.city)}` : "";
      showState(`<strong>No jobs found</strong>
        <p>Nothing matches ${what}${where}. Try another role or city.</p>
        <button type="button" data-action="clear">Clear filters</button>`);
    }
    if (scrollToTop) {
      const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
      resultsHead.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
    }
  } catch (err) {
    if (err.name === "AbortError") return;
    listEl.innerHTML = "";
    countEl.textContent = "";
    renderPager(1, 1);
    showState(`<strong>Couldn’t load jobs</strong>
      <p>The server didn’t respond. Check your connection and try again.</p>
      <button type="button" data-action="retry">Try again</button>`);
  } finally {
    if (!signal.aborted) listEl.setAttribute("aria-busy", "false");
  }
}

stateEl.addEventListener("click", (e) => {
  const action = e.target.closest("button")?.dataset.action;
  if (action === "clear") {
    state.q = ""; state.city = ""; state.page = 1; searchInput.value = "";
    markChip("");
    loadJobs();
    searchInput.focus();
  } else if (action === "retry") {
    init();
  }
});

/* ---------- shareable URL: ?city=Pune&q=analyst&page=2 ---------- */

function syncUrl() {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.city) p.set("city", state.city);
  if (state.page > 1) p.set("page", state.page);
  const s = p.toString();
  history.replaceState(null, "", s ? `?${s}` : location.pathname);
}

async function init() {
  const params = new URLSearchParams(location.search);
  state.q = (params.get("q") || "").trim();
  state.page = Math.max(1, parseInt(params.get("page"), 10) || 1);
  searchInput.value = state.q;
  listEl.innerHTML = skeletons();
  showState("");
  try {
    const { data: cities } = await getJSON("/cities");
    state.city = cities.includes(params.get("city")) ? params.get("city") : "";
    renderChips(cities);
  } catch {
    // chips are optional; the job list below still reports the error
  }
  loadJobs();
}

init();
