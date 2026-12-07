// The page never filters data itself: every change asks the server.
//   GET /cities              -> ["Bengaluru", ...]   (city chips)
//   GET /jobs?city=&q=       -> filtered, sorted jobs
const API_BASE = ""; // same origin: the server that serves this page also serves the API

const $ = (id) => document.getElementById(id);
const searchInput = $("q"), chipsEl = $("cities"), listEl = $("list"), countEl = $("count"), stateEl = $("state");

const state = { q: "", city: "" };
let inFlight = null;   // AbortController of the current /jobs request
const SEARCH_DELAY_MS = 300;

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

const dayFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const PIN = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5a4.75 4.75 0 0 0-4.75 4.75c0 3.4 4.1 7.7 4.27 7.88a.67.67 0 0 0 .96 0c.17-.18 4.27-4.48 4.27-7.88A4.75 4.75 0 0 0 8 1.5Zm0 6.5a1.75 1.75 0 1 1 0-3.5 1.75 1.75 0 0 1 0 3.5Z"/></svg>';

// Job data goes into innerHTML, so every value is escaped and links are http(s) only.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(u) ? u : "#");
const plural = (n) => (n === 1 ? "1 job" : `${n} jobs`);

async function getJSON(path, signal) {
  const res = await fetch(API_BASE + path, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return res.json();
}

/* ---------- city chips ---------- */

function renderChips(cities) {
  const all = [{ value: "", label: "All cities" }, ...cities.map((c) => ({ value: c, label: c }))];
  chipsEl.innerHTML = all
    .map((c) => `<button type="button" class="chip" data-city="${esc(c.value)}" aria-pressed="${c.value === state.city}">${esc(c.label)}</button>`)
    .join("");
}

chipsEl.addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  state.city = chip.dataset.city;
  for (const c of chipsEl.children) c.setAttribute("aria-pressed", String(c === chip));
  loadJobs();
});

/* ---------- search box (debounced) ---------- */

const runSearch = debounce((value) => {
  const q = value.trim();
  if (q === state.q) return; // e.g. only a trailing space was added: nothing new to ask the server
  state.q = q;
  loadJobs();
}, SEARCH_DELAY_MS);

searchInput.addEventListener("input", () => runSearch(searchInput.value));
searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") runSearch.flush(); // Enter = search now, don't wait
});

/* ---------- jobs ---------- */

function skeletons(n = 6) {
  const one = `<li class="card skeleton" aria-hidden="true">
    <div class="card-head"><div class="logo"></div>
      <div class="card-title"><div class="bar" style="width:70%"></div><div class="bar" style="width:40%;margin-top:8px"></div></div></div>
    <div class="card-foot"><div class="bar" style="width:45%"></div></div></li>`;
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
    <div class="card-foot">
      <div class="tags">
        <span class="tag">${PIN}${esc(j.city)}</span>
        <span class="tag">${esc(j.experience)}</span>
      </div>
      <a class="apply" href="${esc(safeUrl(j.url))}" target="_blank" rel="noopener noreferrer"
         aria-label="Apply for ${esc(j.title)} at ${esc(j.company)}">Apply</a>
    </div>
  </li>`;
}

function showState(html) {
  stateEl.innerHTML = html;
  stateEl.hidden = !html;
}

async function loadJobs() {
  syncUrl();
  inFlight?.abort(); // a newer request replaces an older one, so results never arrive out of order
  inFlight = new AbortController();
  const { signal } = inFlight;

  listEl.setAttribute("aria-busy", "true");
  if (!listEl.children.length) listEl.innerHTML = skeletons();

  const params = new URLSearchParams();
  if (state.city) params.set("city", state.city);
  if (state.q) params.set("q", state.q);

  try {
    const jobs = await getJSON(`/jobs?${params}`, signal);
    listEl.innerHTML = jobs.map(jobCard).join("");
    const where = state.city ? ` in ${state.city}` : "";
    countEl.textContent = `${plural(jobs.length)}${where}`;
    if (jobs.length) {
      showState("");
    } else {
      const what = state.q ? `“${esc(state.q)}”` : "this filter";
      showState(`<strong>No jobs found</strong>
        <p>Nothing matches ${what}${esc(where)}. Try another role or city.</p>
        <button type="button" data-action="clear">Clear filters</button>`);
    }
  } catch (err) {
    if (err.name === "AbortError") return;
    listEl.innerHTML = "";
    countEl.textContent = "";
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
    state.q = ""; state.city = ""; searchInput.value = "";
    for (const c of chipsEl.children) c.setAttribute("aria-pressed", String(c.dataset.city === ""));
    loadJobs();
    searchInput.focus();
  } else if (action === "retry") {
    init();
  }
});

/* ---------- shareable URL: ?city=Pune&q=analyst ---------- */

function syncUrl() {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.city) p.set("city", state.city);
  const s = p.toString();
  history.replaceState(null, "", s ? `?${s}` : location.pathname);
}

async function init() {
  const params = new URLSearchParams(location.search);
  state.q = (params.get("q") || "").trim();
  searchInput.value = state.q;
  listEl.innerHTML = skeletons();
  showState("");
  try {
    const cities = await getJSON("/cities");
    state.city = cities.includes(params.get("city")) ? params.get("city") : "";
    renderChips(cities);
  } catch {
    // chips are optional; the job list below still reports the error
  }
  loadJobs();
}

init();
