import json

import pytest

from collectors.base import SourceError, html_to_text, to_iso_date
from collectors.pages import extract_jobpostings, jobposting_to_raw
from collectors.sources import (ArbeitnowCollector, AshbyCollector, GreenhouseCollector,
                                LeverCollector, RemotiveCollector)


class FakeHttp:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        for key, val in self.responses.items():
            if key in url:
                if isinstance(val, Exception):
                    raise val
                return val
        raise SourceError(f"404 not found: {url}")


SETTINGS = {"search_terms": ["robotics engineer"]}


def test_html_to_text_handles_double_escaped_greenhouse_html():
    assert html_to_text("&lt;p&gt;ROS 2 &amp;amp; SLAM&lt;/p&gt;") == "ROS 2 & SLAM"


def test_to_iso_date_variants():
    assert to_iso_date(1797479719) == "2026-12-17"
    assert to_iso_date(1797479719000) == "2026-12-17"
    assert to_iso_date("2026-12-01T10:00:00Z") == "2026-12-01"
    assert to_iso_date("garbage") == ""


def test_arbeitnow_parses_and_stops_without_next():
    http = FakeHttp({"arbeitnow": {"data": [{"slug": "x", "company_name": "ACME", "title": "ROS Engineer",
                                             "description": "<p>ROS</p>", "remote": False, "url": "https://a/x",
                                             "tags": [], "job_types": ["Full Time"], "location": "Berlin",
                                             "created_at": 1797479719}], "links": {"next": None}}})
    jobs = list(ArbeitnowCollector({"max_pages": 3}, SETTINGS, http).collect())
    assert len(jobs) == 1 and jobs[0].company == "ACME" and jobs[0].country_hint == "DE"
    assert len(http.calls) == 1


def test_greenhouse_bad_board_is_warning_not_crash():
    http = FakeHttp({"/good/": {"jobs": [{"title": "Robotics Engineer", "absolute_url": "https://g/1",
                                          "location": {"name": "London, UK"}, "content": "&lt;p&gt;ROS&lt;/p&gt;",
                                          "updated_at": "2026-12-01T00:00:00Z"}]}})
    c = GreenhouseCollector({"boards": ["missing", "good"]}, SETTINGS, http)
    jobs = list(c.collect())
    assert len(jobs) == 1 and jobs[0].description == "ROS"
    assert c.warnings and "missing" in c.warnings[0]


def test_lever_and_ashby_and_remotive_shapes():
    lever = FakeHttp({"lever": [{"text": "SLAM Engineer", "hostedUrl": "https://l/1", "categories": {"location": "Pune", "commitment": "Full-time"},
                                 "descriptionPlain": "SLAM", "lists": [{"text": "Req", "content": "<li>C++</li>"}], "createdAt": 1797479719000}]})
    j = list(LeverCollector({"companies": ["acme"]}, SETTINGS, lever).collect())[0]
    assert j.title == "SLAM Engineer" and "C++" in j.description and j.date_posted == "2026-12-17"
    ashby = FakeHttp({"ashby": {"jobs": [{"title": "Perception", "jobUrl": "https://a/1", "location": "Tokyo", "isListed": True,
                                          "descriptionPlain": "OpenCV", "publishedAt": "2026-12-01T00:00:00Z",
                                          "address": {"postalAddress": {"addressCountry": "Japan"}}},
                                         {"title": "Hidden", "jobUrl": "https://a/2", "isListed": False}]}})
    jobs = list(AshbyCollector({"boards": ["acme"]}, SETTINGS, ashby).collect())
    assert len(jobs) == 1 and jobs[0].country_hint == "JP"
    rem = FakeHttp({"remotive": {"jobs": [{"id": 1, "title": "Robotics SWE", "company_name": "R", "url": "https://r/1",
                                           "candidate_required_location": "Worldwide", "description": "x",
                                           "publication_date": "2026-12-01T00:00:00"}]}})
    jobs = list(RemotiveCollector({}, SETTINGS, rem).collect())
    assert jobs[0].remote is True and jobs[0].location.startswith("Remote")


def test_jsonld_jobposting_extraction():
    page = """<html><script type="application/ld+json">""" + json.dumps({
        "@context": "https://schema.org", "@type": "JobPosting", "title": "Research Engineer - Robotics",
        "hiringOrganization": {"name": "Uni Lab"}, "datePosted": "2026-12-01", "validThrough": "2027-01-15",
        "description": "<p>ROS 2 and SLAM</p>",
        "jobLocation": {"address": {"addressLocality": "Delft", "addressCountry": "NL"}}}) + "</script></html>"
    posts = extract_jobpostings(page)
    assert len(posts) == 1
    raw = jobposting_to_raw(posts[0], "https://uni/vacancies", "Career page")
    assert raw.deadline == "2027-01-15" and raw.country_hint == "NL" and raw.company == "Uni Lab"


def test_workable_widget_shape():
    from collectors.sources import WorkableCollector
    http = FakeHttp({"workable": {"name": "Botsync", "jobs": [{
        "title": "Robotics Software Engineer - L1", "shortcode": "3A91BA959E", "url": "https://apply.workable.com/j/3A91BA959E",
        "employment_type": "Full-time", "telecommuting": False, "published_on": "2026-07-31",
        "description": "<p>ROS 2 on Ubuntu</p>",
        "locations": [{"country": "India", "countryCode": "IN", "city": "Bengaluru", "region": "Karnataka"}]}]}})
    j = list(WorkableCollector({"accounts": [{"botsync-1": "Botsync"}]}, SETTINGS, http).collect())[0]
    assert j.company == "Botsync" and j.country_hint == "IN" and "Bengaluru" in j.location and j.description == "ROS 2 on Ubuntu"


def test_adzuna_plan_prioritises_india(monkeypatch):
    from collectors.sources import AdzunaCollector
    cfg = {"priority_countries": ["in"], "priority_terms": ["ros", "slam"], "countries": ["gb", "de"],
           "terms_per_run": 2, "min_interval_hours": 3, "other_countries_every_n_runs": 2}
    plans = []
    for hour in (0, 3):
        monkeypatch.setattr("collectors.sources.time.time", lambda h=hour: h * 3600)
        plans.append(AdzunaCollector(cfg, {"search_terms": ["a", "b", "c"]}, None)._plan())
    for plan in plans:
        assert ("in", "ros") in plan and ("in", "slam") in plan
    assert sum(1 for c, _ in plans[0] + plans[1] if c != "in") == 4      # others only on alternate runs
