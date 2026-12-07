"""Tiny job feed for freshers. Read data/jobs.json, clean it, and filter it."""
import json, re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

CITY_ALIASES = {"bangalore": "Bengaluru", "gurgaon": "Gurugram", "delhi": "New Delhi", "navi mumbai": "Mumbai"}

TRACKING_PARAMS = {"gclid", "fbclid", "mc_cid", "mc_eid", "ref"}

def load(path="data/jobs.json"):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def normalize_city(city):
    """'  bangalore ' -> 'Bengaluru', 'PUNE' -> 'Pune'. Alias lookup ignores case."""
    c = " ".join(city.split())
    return CITY_ALIASES.get(c.lower(), c.title())

def min_years(experience):
    """Smallest number of years a post accepts. 'Fresher'/'Internship' = 0."""
    e = experience.lower()
    if "fresher" in e or "intern" in e:
        return 0
    nums = re.findall(r"\d+", e)
    return min(int(n) for n in nums) if nums else None

def is_fresher(job):
    """A post is for freshers if it accepts 0 or 1 years."""
    y = min_years(job["experience"])
    return y is not None and y <= 1

def canonical_url(url):
    """Drop tracking params (utm_*, gclid, ...) and the #fragment so copies of one link compare equal."""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), ""))

def _fold(text):
    return " ".join(text.split()).casefold()

def dedupe(jobs):
    """Remove the same post listed twice: same company + title + city + link,
    ignoring case, extra spaces, city aliases and tracking params on the link.
    Posts that share company/title/city but have different links are different posts.
    Keeps the first copy."""
    seen, out = set(), []
    for j in jobs:
        k = (_fold(j["company"]), _fold(j["title"]), _fold(normalize_city(j["city"])),
             canonical_url(j.get("url", "")))
        if k not in seen:
            seen.add(k)
            out.append(j)
    return out

def clean(jobs):
    """Normalise cities, then dedupe. Every post, fresher or not."""
    return dedupe([dict(j, city=normalize_city(j["city"])) for j in jobs])

def fresher_feed(jobs):
    return [j for j in clean(jobs) if is_fresher(j)]

def paginate(items, page=1, per_page=12):
    """Cut one page out of an already sorted list. Pages start at 1.
    Returns (page_items, total, total_pages). A page past the end is empty."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be 1 or more")
    total = len(items)
    total_pages = max(1, -(-total // per_page))  # ceiling division
    start = (page - 1) * per_page
    return items[start:start + per_page], total, total_pages

def search(jobs, city=None, role_contains=None, fresher_only=True):
    """Filter the cleaned feed by city (aliases and case ignored) and by a
    case-insensitive substring of the title. Newest first, ties by id."""
    pool = fresher_feed(jobs) if fresher_only else clean(jobs)
    if city and city.strip():
        target = normalize_city(city)
        pool = [j for j in pool if j["city"] == target]
    if role_contains and role_contains.strip():
        needle = _fold(role_contains)
        pool = [j for j in pool if needle in _fold(j["title"])]
    pool = sorted(pool, key=lambda j: j.get("id", ""))
    return sorted(pool, key=lambda j: j.get("posted_on", ""), reverse=True)
