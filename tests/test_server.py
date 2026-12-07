import json, threading, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

import pytest

import server


@pytest.fixture(scope="module")
def base_url():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)  # port 0 = any free port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def get(url):
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_jobs_filters_on_the_server(base_url):
    status, headers, body = get(f"{base_url}/jobs?city=bangalore&q=ANALYST")
    jobs = json.loads(body)
    assert status == 200
    assert headers["Content-Type"].startswith("application/json")
    assert jobs and all(j["city"] == "Bengaluru" and "analyst" in j["title"].lower() for j in jobs)
    dates = [j["posted_on"] for j in jobs]
    assert dates == sorted(dates, reverse=True)


def test_jobs_without_filters_returns_whole_fresher_feed(base_url):
    assert len(json.loads(get(f"{base_url}/jobs")[2])) == 206
    assert len(json.loads(get(f"{base_url}/jobs?city=&q=")[2])) == 206


def test_cities_lists_cleaned_city_names(base_url):
    status, _, body = get(f"{base_url}/cities")
    assert status == 200
    assert json.loads(body) == ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai", "New Delhi", "Pune", "Remote"]


def test_health(base_url):
    status, _, body = get(f"{base_url}/health")
    assert status == 200 and json.loads(body)["status"] == "ok"


def test_serves_the_page(base_url):
    status, headers, body = get(f"{base_url}/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b"app.js" in body


def test_unknown_path_is_json_404(base_url):
    status, _, body = get(f"{base_url}/../server.py")
    assert status == 404 and "error" in json.loads(body)


def test_env_file_does_not_override_real_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nJOBFEED_A=from_file\nJOBFEED_B='quoted'\n", encoding="utf-8")
    monkeypatch.setenv("JOBFEED_A", "from_env")
    monkeypatch.delenv("JOBFEED_B", raising=False)
    server.load_env(env)
    import os
    assert os.environ["JOBFEED_A"] == "from_env"
    assert os.environ["JOBFEED_B"] == "quoted"


def test_jobs_paginates_with_total_headers(base_url):
    status, headers, body = get(f"{base_url}/jobs?page=2&per_page=12")
    jobs = json.loads(body)
    assert status == 200
    assert len(jobs) == 12
    assert headers["X-Total-Count"] == "206"
    assert headers["X-Total-Pages"] == "18"
    assert headers["X-Page"] == "2"
    assert "X-Total-Count" in headers["Access-Control-Expose-Headers"]
    whole = json.loads(get(f"{base_url}/jobs")[2])
    assert jobs == whole[12:24]  # page 2 is exactly items 13-24 of the full sorted list


def test_last_page_and_past_the_end(base_url):
    assert len(json.loads(get(f"{base_url}/jobs?page=18&per_page=12")[2])) == 206 - 17 * 12
    status, headers, body = get(f"{base_url}/jobs?page=99&per_page=12")
    assert status == 200 and json.loads(body) == [] and headers["X-Total-Pages"] == "18"


def test_pagination_combines_with_filters(base_url):
    _, headers, body = get(f"{base_url}/jobs?city=Pune&page=1&per_page=5")
    assert all(j["city"] == "Pune" for j in json.loads(body))
    assert headers["X-Total-Count"] == "34"


@pytest.mark.parametrize("query", ["page=0", "page=abc", "per_page=0", "per_page=51", "page=-1"])
def test_bad_pagination_params_are_400(base_url, query):
    status, _, body = get(f"{base_url}/jobs?{query}")
    assert status == 400 and "error" in json.loads(body)
