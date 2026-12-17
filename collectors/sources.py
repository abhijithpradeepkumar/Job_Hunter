"""Public job APIs. Each class turns one source's response into RawJob
objects. Errors on one board/country are recorded as warnings so the
rest of the source still runs."""
from __future__ import annotations

import os
import time
from typing import Iterable

from .base import BaseCollector, RawJob, SourceError, html_to_text, to_iso_date


def _entries(items):
    """Board lists accept 'slug' or {'slug': 'Display Name'}."""
    for it in items or []:
        if isinstance(it, dict):
            for slug, name in it.items():
                yield str(slug), str(name)
        else:
            yield str(it), str(it).replace("-", " ").title()


class AdzunaCollector(BaseCollector):
    """https://developer.adzuna.com - needs ADZUNA_APP_ID and ADZUNA_APP_KEY."""
    name = "adzuna"
    needs_credentials = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")
    URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"

    def _terms_for_this_run(self) -> list[str]:
        terms = self.settings.get("search_terms", [])
        n = min(self.config.get("terms_per_run", 3), len(terms))
        if not terms:
            return []
        start = (int(time.time() // 3600) // max(1, self.config.get("min_interval_hours", 6))) * n
        return [terms[(start + i) % len(terms)] for i in range(n)]

    def _plan(self) -> list[tuple[str, str]]:
        """India (priority countries) on every run with all its terms; other
        countries on alternate runs with a rotating subset. Keeps the daily
        call count within Adzuna's free tier."""
        plan = []
        priority = [c.lower() for c in self.config.get("priority_countries", ["in"])]
        for c in priority:
            for t in self.config.get("priority_terms") or self.settings.get("search_terms", []):
                plan.append((c, t))
        bucket = int(time.time() // 3600) // max(1, self.config.get("min_interval_hours", 3))
        if bucket % max(1, self.config.get("other_countries_every_n_runs", 2)) == 0:
            for c in self.config.get("countries", []):
                if c.lower() not in priority:
                    plan.extend((c, t) for t in self._terms_for_this_run())
        return plan

    def collect(self) -> Iterable[RawJob]:
        app_id, app_key = os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_APP_KEY"]
        for country, term in self._plan():
            params = {"app_id": app_id, "app_key": app_key, "what": term,
                      "results_per_page": self.config.get("results_per_page", 50),
                      "max_days_old": self.config.get("max_days_old", 30),
                      "content-type": "application/json"}
            try:
                data = self.http.get(self.URL.format(country=country), params=params)
            except SourceError as exc:
                self.warn(f"{country}/{term}: {exc}")
                continue
            for r in data.get("results", []):
                sal = ""
                if r.get("salary_min"):
                    lo, hi = int(r["salary_min"]), int(r.get("salary_max") or r["salary_min"])
                    sal = f"{lo:,}" if lo == hi else f"{lo:,} - {hi:,}"
                    if r.get("salary_is_predicted") in ("1", 1):
                        sal += " (Adzuna estimate)"
                yield RawJob(
                    title=r.get("title", ""), company=(r.get("company") or {}).get("display_name", ""),
                    url=r.get("redirect_url", ""), source="Adzuna",
                    location=(r.get("location") or {}).get("display_name", ""),
                    description=html_to_text(r.get("description")),
                    employment_type=" ".join(x for x in (r.get("contract_time"), r.get("contract_type")) if x),
                    salary=sal, date_posted=to_iso_date(r.get("created")),
                    country_hint=country.upper(),
                    extra={"description_is_snippet": True})


class WorkableCollector(BaseCollector):
    """Public Workable job widgets: apply.workable.com/api/v1/widget/accounts/<account>"""
    name = "workable"
    URL = "https://apply.workable.com/api/v1/widget/accounts/{account}"

    def collect(self) -> Iterable[RawJob]:
        for account, display in _entries(self.config.get("accounts")):
            try:
                data = self.http.get(self.URL.format(account=account), params={"details": "true"})
            except SourceError as exc:
                self.warn(f"account '{account}': {exc}")
                continue
            company = (data.get("name") or "").strip() or display
            for j in data.get("jobs", []):
                locs = j.get("locations") or [{"city": j.get("city"), "region": j.get("state"), "country": j.get("country")}]
                loc = "; ".join(", ".join(x for x in (l.get("city"), l.get("region"), l.get("country")) if x) for l in locs)
                cc = (locs[0].get("countryCode") or "") if locs else ""
                yield RawJob(
                    title=j.get("title", ""), company=company,
                    url=j.get("url") or j.get("shortlink") or j.get("application_url", ""),
                    source=f"Workable ({account})", location=loc,
                    description=html_to_text(j.get("description")),
                    employment_type=j.get("employment_type", ""),
                    date_posted=to_iso_date(j.get("published_on") or j.get("created_at")),
                    remote=bool(j.get("telecommuting")) or None,
                    country_hint=cc.upper() if len(cc) == 2 else "")


class ArbeitnowCollector(BaseCollector):
    """https://www.arbeitnow.com/api/job-board-api - free, no key. Mostly
    Germany/EU. No search parameter, so pages are fetched and filtered later."""
    name = "arbeitnow"
    URL = "https://www.arbeitnow.com/api/job-board-api"

    def collect(self) -> Iterable[RawJob]:
        for page in range(1, self.config.get("max_pages", 5) + 1):
            data = self.http.get(self.URL, params={"page": page})
            jobs = data.get("data", [])
            for j in jobs:
                yield RawJob(
                    title=j.get("title", ""), company=j.get("company_name", ""), url=j.get("url", ""),
                    source="Arbeitnow", location=j.get("location", ""),
                    description=html_to_text(j.get("description")),
                    employment_type=", ".join(j.get("job_types") or []),
                    date_posted=to_iso_date(j.get("created_at")), remote=j.get("remote"),
                    country_hint="" if j.get("remote") else "DE",
                    extra={"tags": j.get("tags") or []})
            if not jobs or not (data.get("links") or {}).get("next"):
                break


class RemotiveCollector(BaseCollector):
    """https://remotive.com/api/remote-jobs - remote jobs, no key. Called
    rarely (min_interval_hours) because Remotive asks for light use."""
    name = "remotive"
    URL = "https://remotive.com/api/remote-jobs"

    def collect(self) -> Iterable[RawJob]:
        seen = set()
        for term in self.settings.get("search_terms", [])[:4]:
            try:
                data = self.http.get(self.URL, params={"search": term, "limit": 100})
            except SourceError as exc:
                self.warn(f"{term}: {exc}")
                continue
            for j in data.get("jobs", []):
                if j.get("id") in seen:
                    continue
                seen.add(j.get("id"))
                yield RawJob(
                    title=j.get("title", ""), company=j.get("company_name", ""), url=j.get("url", ""),
                    source="Remotive",
                    location=f"Remote ({j.get('candidate_required_location') or 'Worldwide'})",
                    description=html_to_text(j.get("description")),
                    employment_type=(j.get("job_type") or "").replace("_", " "),
                    salary=j.get("salary") or "", date_posted=to_iso_date(j.get("publication_date")),
                    remote=True, extra={"candidate_required_location": j.get("candidate_required_location")})


class GreenhouseCollector(BaseCollector):
    """Public Greenhouse job boards: boards-api.greenhouse.io/v1/boards/<token>/jobs"""
    name = "greenhouse"
    URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"

    def collect(self) -> Iterable[RawJob]:
        for board, _display in _entries(self.config.get("boards")):
            try:
                data = self.http.get(self.URL.format(board=board), params={"content": "true"})
            except SourceError as exc:
                self.warn(f"board '{board}': {exc}")
                continue
            for j in data.get("jobs", []):
                company = (j.get("company_name") or board).strip()
                yield RawJob(
                    title=j.get("title", ""), company=company, url=j.get("absolute_url", ""),
                    source=f"Greenhouse ({board})", location=(j.get("location") or {}).get("name", ""),
                    description=html_to_text(j.get("content")),
                    date_posted=to_iso_date(j.get("first_published") or j.get("updated_at")),
                    extra={"board": board})


class LeverCollector(BaseCollector):
    """Public Lever postings: api.lever.co/v0/postings/<company>?mode=json"""
    name = "lever"
    URL = "https://api.lever.co/v0/postings/{company}"

    def collect(self) -> Iterable[RawJob]:
        for company, display in _entries(self.config.get("companies")):
            try:
                data = self.http.get(self.URL.format(company=company), params={"mode": "json"})
            except SourceError as exc:
                self.warn(f"company '{company}': {exc}")
                continue
            for j in data if isinstance(data, list) else []:
                cats = j.get("categories") or {}
                parts = [j.get("descriptionPlain") or html_to_text(j.get("description"))]
                for lst in j.get("lists") or []:
                    parts.append(f"{lst.get('text', '')}\n{html_to_text(lst.get('content'))}")
                parts.append(j.get("additionalPlain") or "")
                sal = ""
                sr = j.get("salaryRange") or {}
                if sr.get("min"):
                    sal = f"{sr.get('currency', '')} {sr['min']:,} - {sr.get('max', sr['min']):,} {sr.get('interval', '')}".strip()
                yield RawJob(
                    title=j.get("text", ""), company=display,
                    url=j.get("hostedUrl") or j.get("applyUrl", ""), source=f"Lever ({company})",
                    location=cats.get("location", ""), description="\n\n".join(p for p in parts if p),
                    employment_type=cats.get("commitment", ""), salary=sal,
                    date_posted=to_iso_date(j.get("createdAt")),
                    remote=(j.get("workplaceType") == "remote") or None,
                    country_hint=(j.get("country") or "").upper())


class AshbyCollector(BaseCollector):
    """Public Ashby boards: api.ashbyhq.com/posting-api/job-board/<board>"""
    name = "ashby"
    URL = "https://api.ashbyhq.com/posting-api/job-board/{board}"

    def collect(self) -> Iterable[RawJob]:
        for board, display in _entries(self.config.get("boards")):
            try:
                data = self.http.get(self.URL.format(board=board), params={"includeCompensation": "true"})
            except SourceError as exc:
                self.warn(f"board '{board}': {exc}")
                continue
            for j in data.get("jobs", []):
                if j.get("isListed") is False:
                    continue
                addr = ((j.get("address") or {}).get("postalAddress") or {})
                comp = j.get("compensation") or {}
                yield RawJob(
                    title=j.get("title", ""), company=display,
                    url=j.get("jobUrl") or j.get("applyUrl", ""), source=f"Ashby ({board})",
                    location=j.get("location", ""),
                    description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
                    employment_type=j.get("employmentType", ""),
                    salary=comp.get("scrapeableCompensationSalarySummary") or "",
                    date_posted=to_iso_date(j.get("publishedAt")), remote=j.get("isRemote"),
                    country_hint=_country_name_to_code(addr.get("addressCountry", "")))


def _country_name_to_code(name: str) -> str:
    from matching.geo import country_from_text
    return country_from_text(name) if name else ""
