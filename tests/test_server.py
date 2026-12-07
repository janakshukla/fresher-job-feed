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
