from jobfeed.feed import canonical_url, clean, dedupe, fresher_feed, load, min_years, paginate, search


def job(id, title="Data Analyst", company="Acme Labs", city="Pune", exp="Fresher", day="2026-11-10", url=None):
    return {"id": id, "title": title, "company": company, "city": city, "experience": exp,
            "posted_on": day, "url": url or f"https://x/{id}"}


def test_min_years_handles_every_format_in_the_data():
    assert min_years("0 to 1 year") == 0
    assert min_years("0-1 years") == 0
    assert min_years("2+ years") == 2
    assert min_years("Freshers welcome") == 0
    assert min_years("Internship") == 0
    assert min_years("3-5 years") == 3


def test_canonical_url_drops_tracking_only():
    assert canonical_url("https://x/1?utm_source=feed&utm_medium=a") == "https://x/1"
    assert canonical_url("https://x/1?id=7&gclid=z#top") == "https://x/1?id=7"


def test_dedupe_matches_city_aliases():
    a = job("A", city="bangalore", url="https://x/1")
    b = job("B", city="Bengaluru", url="https://x/1?utm_source=feed")
    assert dedupe([a, b]) == [a]


def test_dedupe_keeps_different_posts_with_same_title():
    a = job("A", url="https://x/1")
    b = job("B", url="https://x/2")
    assert len(dedupe([a, b])) == 2


def test_fresher_feed_normalises_cities_and_drops_seniors():
    feed = fresher_feed([job("A", city="PUNE"), job("B", exp="1-3 years", city="gurgaon"), job("C", exp="2+ years")])
    assert [(j["id"], j["city"]) for j in feed] == [("A", "Pune"), ("B", "Gurugram")]


def test_search_filters_by_city_alias_and_title_case_insensitively():
    jobs = [job("A", city="Bengaluru"), job("B", city="bangalore", title="DATA ANALYST"),
            job("C", city="Pune"), job("D", city="Bengaluru", title="Sales Executive")]
    assert [j["id"] for j in search(jobs, city="Bangalore", role_contains="analyst")] == ["A", "B"]


def test_search_sorts_newest_first_then_by_id():
    jobs = [job("B", day="2026-11-01"), job("C", day="2026-11-20"), job("A", day="2026-11-20")]
    assert [j["id"] for j in search(jobs)] == ["A", "C", "B"]


def test_search_fresher_only_false_returns_all_cleaned_posts():
    jobs = [job("A"), job("B", exp="5+ years"), job("C", url="https://x/A?utm_source=feed")]
    assert [j["id"] for j in search(jobs, fresher_only=False)] == ["A", "B"]


def test_empty_filters_mean_no_filter():
    jobs = [job("A"), job("B", city="Remote")]
    assert len(search(jobs, city="", role_contains="  ")) == 2


def test_real_data_counts():
    jobs = load()
    assert len(clean(jobs)) == 300  # 25 rows are tracking-link copies
    feed = fresher_feed(jobs)
    assert len(feed) == 206
    assert len({j["city"] for j in feed}) == 7


def test_paginate_slices_and_counts_pages():
    items = list(range(25))
    assert paginate(items, 1, 10) == (list(range(10)), 25, 3)
    assert paginate(items, 3, 10) == ([20, 21, 22, 23, 24], 25, 3)
    assert paginate(items, 4, 10) == ([], 25, 3)          # past the end: empty, not an error
    assert paginate([], 1, 10) == ([], 0, 1)              # no results is still "page 1 of 1"


def test_paginate_rejects_bad_numbers():
    import pytest
    with pytest.raises(ValueError):
        paginate([1], 0, 10)
    with pytest.raises(ValueError):
        paginate([1], 1, 0)
