"""Job feed web service: JSON API + the web page, standard library only.

    python server.py
    -> http://localhost:8000          the page
    -> http://localhost:8000/jobs     GET /jobs?city=Pune&q=analyst[&page=1&per_page=12]
    -> http://localhost:8000/cities   cities that have fresher jobs
    -> http://localhost:8000/health   for the host's health check

Settings come from environment variables, optionally from a .env file
(see .env.example). Real environment variables always win over .env.
"""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jobfeed.feed import fresher_feed, load, paginate, search

ROOT = Path(__file__).resolve().parent


def load_env(path=ROOT / ".env"):
    """Tiny .env reader: KEY=VALUE per line, # for comments. Doesn't override real env vars."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()

DATA_PATH = ROOT / os.environ.get("DATA_PATH", "data/jobs.json")
CORS_ORIGIN = os.environ.get("CORS_ORIGIN", "*")
MAX_PARAM_LENGTH = 100
DEFAULT_PER_PAGE = 12
MAX_PER_PAGE = 50
# Browsers hide custom response headers from cross-site JS unless they're listed in
# Access-Control-Expose-Headers.
PAGINATION_HEADERS = ("X-Total-Count", "X-Total-Pages", "X-Page", "X-Per-Page")

WEB_DIR = ROOT / "web"
STATIC_FILES = {  # explicit allowlist: no way to read files outside web/
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}

JOBS = load(DATA_PATH)
CITIES = sorted({j["city"] for j in fresher_feed(JOBS)})


def first_param(params, key):
    """parse_qs gives lists (?city=a&city=b). Take the first, cap its length."""
    value = params.get(key, [None])[0]
    return value[:MAX_PARAM_LENGTH] if value else None


class Handler(BaseHTTPRequestHandler):
    server_version = "JobFeed/1.0"

    def do_GET(self):
        parts = urlsplit(self.path)
        path = parts.path

        if path in ("/jobs", "/jobs/"):
            return self.get_jobs(parse_qs(parts.query))
        if path == "/cities":
            return self.send_json(200, CITIES)
        if path == "/health":
            return self.send_json(200, {"status": "ok", "jobs": len(JOBS)})
        if path in STATIC_FILES:
            return self.send_file(*STATIC_FILES[path])
        self.send_json(404, {"error": "Not found. Try GET /jobs?city=Pune&q=analyst"})

    def get_jobs(self, params):
        """GET /jobs?city=&q=            -> every match (JSON array, as the issue asks)
           GET /jobs?...&page=2&per_page=12 -> one page of matches (still an array);
           totals go in X-Total-Count / X-Total-Pages headers, like GitHub's API."""
        jobs = search(JOBS, city=first_param(params, "city"), role_contains=first_param(params, "q"))
        if "page" not in params and "per_page" not in params:
            return self.send_json(200, jobs)

        try:
            page = int(first_param(params, "page") or 1)
            per_page = int(first_param(params, "per_page") or DEFAULT_PER_PAGE)
        except ValueError:
            return self.send_json(400, {"error": "page and per_page must be whole numbers"})
        if page < 1 or not 1 <= per_page <= MAX_PER_PAGE:
            return self.send_json(400, {"error": f"page must be 1 or more; per_page between 1 and {MAX_PER_PAGE}"})

        items, total, total_pages = paginate(jobs, page, per_page)
        self.send_json(200, items, headers={
            "X-Total-Count": total,
            "X-Total-Pages": total_pages,
            "X-Page": page,
            "X-Per-Page": per_page,
        })

    def send_json(self, status, body, headers=None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", CORS_ORIGIN)
        self.send_header("Access-Control-Expose-Headers", ", ".join(PAGINATION_HEADERS))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, str(value))
        self.write_body(data)

    def send_file(self, name, content_type):
        data = (WEB_DIR / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.write_body(data)

    def write_body(self, data):
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)


def main():
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Job feed on http://localhost:{port}  ({len(JOBS)} posts from {DATA_PATH.name})", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
