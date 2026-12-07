# Fresher Job Feed

A job feed for freshers and interns. It cleans 325 raw job posts into a reliable feed, serves it through a small JSON API, and shows it on a mobile-first web page. Filtering, sorting and paging all happen on the server.

| | |
|---|---|
| **Live site** | https://fresher-job-feed.onrender.com |
| **API** | https://fresher-job-feed.onrender.com/jobs?city=Pune&q=analyst |
| **Health check** | https://fresher-job-feed.onrender.com/health |
| **Source code** | https://github.com/janakshukla/fresher-job-feed |

> Hosted on Render's free plan. The app sleeps after about 15 idle minutes, so the first visit after that can take 30–60 seconds. Later visits are instant.

---

## Contents

1. [What was asked and what was delivered](#1-what-was-asked-and-what-was-delivered)
2. [What was broken and how it was fixed](#2-what-was-broken-and-how-it-was-fixed)
3. [API reference](#3-api-reference)
4. [The web page](#4-the-web-page)
5. [How it works](#5-how-it-works)
6. [Run it locally](#6-run-it-locally)
7. [Configuration](#7-configuration)
8. [Tests](#8-tests)
9. [Deployment](#9-deployment)
10. [Decisions and trade-offs](#10-decisions-and-trade-offs)
11. [Known limitations](#11-known-limitations)

---

## 1. What was asked and what was delivered

The brief is in [`ISSUE.md`](ISSUE.md).

| # | Ask | Status |
|---|---|---|
| 1 | Fix the bug: freshers missing; "0-2 yrs" and "1-3 years" judged wrongly; case-sensitive city and duplicate cleaning. Make all tests pass without editing them. | ✅ Done. The original tests are untouched and pass. The feed went from **132 to 206** fresher jobs. |
| 2 | Add `search(jobs, city=None, role_contains=None, fresher_only=True)` and `GET /jobs?city=Pune&q=analyst`, returning JSON newest first. | ✅ Done, plus optional server-side pagination. |
| 3 | A mobile-first page with a city filter and a search box, deployed. | ✅ Live at the link above. |
| 4 | `NOTES.md`: what broke, what changed, what was thrown away (max 10 lines). | ✅ [`NOTES.md`](NOTES.md) |

The function names are unchanged (`normalize_city`, `min_years`, `is_fresher`, `dedupe`, `fresher_feed`, `search`), so external tests can call them.

---

## 2. What was broken and how it was fixed

### Experience parsing used the wrong number
`min_years("0-2 yrs")` returned **2** instead of 0, because it took the *last* number in the text. "1-3 years" returned 3. Both are fresher-friendly, so these posts were wrongly dropped.

**Fix:** take the **smallest** number.

```python
nums = re.findall(r"\d+", e)
return min(int(n) for n in nums) if nums else None
```

### City aliases were case-sensitive
The alias table has lowercase keys (`"bangalore"`), but lookups used the raw value, so `"Bangalore"` and `"bangalore"` were treated differently.

**Fix:** look up the lowercased, space-collapsed name. `"Bangalore"`, `" BANGALORE "` and `"bangalore"` all become **Bengaluru**, and `"PUNE"` becomes **Pune**.

### Duplicate removal missed real duplicates and merged different posts
The old key was the raw `(company, title, city)`. Profiling the data showed two problems:
- **Missed duplicates:** `"DATA ANALYST"` vs `"Data Analyst"`, and `"pune"` vs `"Pune"`, didn't match.
- **Wrong merges:** 56 groups share company, title and city but are *different* posts, with different links, experience levels and dates. Example: J001 and J271.

The only true duplicates in the data are **25 rows** that repeat another row's link with `?utm_source=feed` added.

**Fix:** the key is now company + title + cleaned city + link with tracking parameters removed (`utm_*`, `gclid`, `fbclid`, …), all case-insensitive.

### Steps ran in the wrong order
`fresher_feed` removed duplicates *before* cleaning city names, so `bangalore` and `Bengaluru` copies could never match.

**Fix:** clean city names → remove duplicates → keep fresher posts.

### Result

| | Before | After |
|---|---|---|
| Unique posts | 249 | **300** |
| Fresher feed | 132 | **206** |
| City spellings in the feed | 12 | **7** (Bengaluru, Gurugram, Hyderabad, Mumbai, New Delhi, Pune, Remote) |

---

## 3. API reference

Base URL: `https://fresher-job-feed.onrender.com`

### `GET /jobs`
Fresher jobs, filtered, **newest first** (ties broken by id).

| Parameter | Required | Meaning |
|---|---|---|
| `city` | no | Exact city after cleaning. `Bangalore`, `bangalore` and `Bengaluru` all match Bengaluru. |
| `q` | no | Case-insensitive text inside the job title. `analyst` matches "Data Analyst". |
| `page` | no | Page number, starting at 1. Send it to get one page instead of every result. |
| `per_page` | no | Results per page, 1–50. Default 12. |

Leaving a parameter out, or sending it empty, means "no filter".

**Example: all matches**
```http
GET /jobs?city=Pune&q=analyst
```
```json
[
  {
    "id": "J156",
    "title": "Data Analyst",
    "company": "Acme Labs",
    "city": "Pune",
    "experience": "0-2 yrs",
    "posted_on": "2026-11-13",
    "url": "https://jobs.example.com/156"
  }
]
```

**Example: one page.** The body is still a plain array; the totals are in response headers.
```http
GET /jobs?page=2&per_page=12
```
```http
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
X-Total-Count: 206
X-Total-Pages: 18
X-Page: 2
X-Per-Page: 12
```
Asking for a page past the end (e.g. `page=99`) returns `[]`.

### `GET /cities`
Cities that have fresher jobs, sorted. Used by the page's city filter.
```json
["Bengaluru", "Gurugram", "Hyderabad", "Mumbai", "New Delhi", "Pune", "Remote"]
```

### `GET /health`
```json
{"status": "ok", "jobs": 325}
```

### Errors
All errors are JSON:

| Status | When | Body |
|---|---|---|
| `400` | `page` or `per_page` isn't a whole number, `page` < 1, or `per_page` outside 1–50 | `{"error": "page must be 1 or more; per_page between 1 and 50"}` |
| `404` | Unknown path | `{"error": "Not found. Try GET /jobs?city=Pune&q=analyst"}` |

---

## 4. The web page

**What it does**
- **Search box:** finds jobs by title, e.g. "analyst" or "intern". It waits until you pause typing (300 ms, called *debouncing*), so typing a word sends **one** request, not one per key. Pressing Enter searches immediately.
- **City filter:** one tap per city, plus "All cities".
- **Pagination:** 12 jobs per page, with Previous / Next and page numbers (`1 … 8 9 10 … 18`). Phones show "Page 5 of 18".
- **Shareable links:** the filters and page are kept in the address, e.g. [`?city=Pune&q=engineer`](https://fresher-job-feed.onrender.com/?city=Pune&q=engineer).
- **Clear states:** loading placeholders, "No jobs found" with a **Clear filters** button, and "Couldn't load jobs" with **Try again**.

**How it's built**
- Plain HTML, CSS and JavaScript, with no framework and no build step.
- The page **never filters data itself**. Every change asks the API. If you search "an" then "analyst" quickly, the older request is cancelled, so results never arrive out of order.
- Every value from the API is escaped before it's displayed, so job text can't inject code into the page.

**Design**
- Clean gray-and-white look: thin borders, very light shadows, Geist font.
- Built mobile-first: one column on phones, two from 720px.
- The search and city filter stay visible (sticky) while scrolling.
- Accessible:
  - Labelled search box.
  - City buttons announce whether they're selected.
  - Result count announced to screen readers.
  - Visible keyboard focus.
  - Text contrast meets WCAG AA.
  - Animations off when the device asks for reduced motion.

---

## 5. How it works

```
 Browser (web/app.js)                    server.py                         jobfeed/feed.py
 ───────────────────                     ─────────                         ───────────────
 type "analyst", tap "Pune"
   └── wait 300 ms ──► GET /jobs?city=Pune&q=analyst&page=1 ──► search() ──► clean cities
                                                                           ► remove duplicates
                                                                           ► keep fresher posts
                                                                           ► filter by city / title
                                                                           ► sort newest first
                                                     paginate() ◄──────────┘
 show 12 cards + pager ◄── JSON array + X-Total-* headers
```

- **One service:** a single Python process serves the web page *and* the API, so there's one deploy, one address, and no cross-site setup.
- **Python standard library only:** no third-party packages at runtime.
- **Data:** `data/jobs.json` is loaded once at startup.

### Project structure
```
jobfeed/feed.py        cleaning, filtering, search and pagination (all the rules live here)
server.py              HTTP server: API routes + serves the page
web/index.html         page structure
web/styles.css         design
web/app.js             calls the API and renders results
data/jobs.json         325 sample posts
tests/                 30 automated tests
render.yaml            Render deployment definition
.env.example           documented settings
NOTES.md               short summary of the fix (issue #4)
```

---

## 6. Run it locally

Requires Python 3.10+.

```bash
git clone https://github.com/janakshukla/fresher-job-feed.git
cd fresher-job-feed
pip install -r requirements-dev.txt   # only pytest; the app itself needs nothing
python -m pytest -q                   # 30 passed
python server.py                      # open http://localhost:8000
```

```bash
curl "http://localhost:8000/jobs?city=Pune&q=analyst"
curl -i "http://localhost:8000/jobs?page=2&per_page=5"   # -i shows the X-Total-* headers
```

---

## 7. Configuration

Settings come from environment variables. For local use, copy `.env.example` to `.env`. Real environment variables always override `.env`, and `.env` is never committed.

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | Port to listen on (Render sets this automatically) |
| `HOST` | `0.0.0.0` | Address to listen on; `0.0.0.0` accepts outside connections |
| `DATA_PATH` | `data/jobs.json` | Job data file |
| `CORS_ORIGIN` | `*` | Which other websites may call the API from a browser |

---

## 8. Tests

```bash
python -m pytest -q    # 30 passed
```

| File | Covers |
|---|---|
| `tests/test_feed.py` | The 3 original tests, **unedited** |
| `tests/test_search.py` | Experience parsing for every format in the data, link cleaning, duplicate rules, feed order, search matching and sorting, pagination maths, and counts on the real data (300 unique / 206 fresher / 7 cities) |
| `tests/test_server.py` | Starts the real server and calls it over HTTP: filters, pagination headers, page 99, bad input → 400, `/cities`, `/health`, the page, path-traversal attempts → 404, and `.env` loading |

---

## 9. Deployment

Hosted on **Render** as a single web service, defined in [`render.yaml`](render.yaml):

- **Build:** installs pytest and **runs all tests**. A failing test stops the deploy, and the previous version keeps running.
- **Start:** `python server.py`.
- **Health check:** Render waits for `/health` to return 200 before sending traffic to a new version.
- **Updates:** every push to `main` redeploys automatically.

To deploy your own copy: fork the repo, then in Render choose **New → Blueprint**, select the repo and click **Apply**.

---

## 10. Decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| The link is part of the duplicate key | The old key merged 56 groups of genuinely different posts. The real duplicates differ only by tracking parameters. | Two posts with identical company, title and city but different links are both kept. |
| Fresher = accepts 0 or 1 years, judged on the experience field only | Matches the original definition in `is_fresher`. | 24 posts titled "Senior Software Engineer" are tagged *Fresher* or *Internship* in the data. They stay in the feed; it's a data problem to raise with whoever owns the source, not something to hide silently. |
| Pagination totals in headers, not a JSON wrapper | The brief says `/jobs` returns a JSON array. This keeps it an array in every case, and `/jobs` without `page` is unchanged. GitHub's API uses the same pattern. | Headers are less visible than a `"total"` field. |
| Python standard library server, not Flask or FastAPI | "Small endpoint, any framework": nothing to install, nothing to break. | For real traffic I'd move to FastAPI + uvicorn (validation, docs, workers). |
| All logic on the server | One tested source of truth. The browser downloads only what it shows, and the design scales to a real database. | A request per filter change (kept cheap with debouncing and cancellation). |
| No "Apply" button | Every link in the sample data points to `jobs.example.com`, a placeholder domain. | Add it back once the data has real links. |
| "Navi Mumbai" → "Mumbai" kept | It's in the original alias table. | Navi Mumbai is technically its own city. |

---

## 11. Known limitations

- **Free hosting sleeps when idle:** the first request after a pause is slow.
- **Data is a static file:** changes need a redeploy.
- **Search matches job titles only**, as the API parameter `role_contains` describes. Searching a company name returns nothing.
- **Every request re-cleans all 325 posts:** that's instant at this size. At scale, clean once at startup or ingest, and move to a database with indexes.
- **Unhandled experience formats:** "Up to 2 years", "one year" and "6 months" aren't in the data and wouldn't parse correctly. They'd need explicit patterns and tests if they appeared.
