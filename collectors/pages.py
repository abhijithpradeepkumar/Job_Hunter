"""Official career pages and RSS feeds.

CareerPageCollector reads schema.org JobPosting JSON-LD, the structured
data many company and university vacancy pages publish for search
engines. robots.txt is checked before every page fetch. No logins,
no CAPTCHA handling, no headless browser."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Iterable

from .base import BaseCollector, RawJob, SourceError, html_to_text, to_iso_date

_LD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)


def extract_jobpostings(page_html: str) -> list[dict]:
    out = []
    for block in _LD_RE.findall(page_html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                t = item.get("@type")
                if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                    out.append(item)
                stack.extend(v for k, v in item.items() if k in ("@graph", "itemListElement", "item"))
            elif isinstance(item, list):
                stack.extend(item)
    return out


def jobposting_to_raw(p: dict, page_url: str, source: str) -> RawJob:
    org = p.get("hiringOrganization") or {}
    locs = p.get("jobLocation") or []
    locs = locs if isinstance(locs, list) else [locs]
    loc_names, country = [], ""
    for loc in locs:
        addr = (loc or {}).get("address") or {}
        if isinstance(addr, dict):
            loc_names.append(", ".join(x for x in (addr.get("addressLocality"), addr.get("addressRegion"),
                                                   _country_str(addr.get("addressCountry"))) if x))
            country = country or _country_str(addr.get("addressCountry"))
    remote = str(p.get("jobLocationType", "")).upper() == "TELECOMMUTE" or None
    sal = ""
    bs = p.get("baseSalary") or {}
    if isinstance(bs, dict) and isinstance(bs.get("value"), dict):
        v = bs["value"]
        sal = f"{bs.get('currency', '')} {v.get('minValue', v.get('value', ''))} - {v.get('maxValue', '')} {v.get('unitText', '')}".strip(" -")
    emp = p.get("employmentType", "")
    return RawJob(
        title=p.get("title", ""), company=(org.get("name") if isinstance(org, dict) else str(org)) or "",
        url=p.get("url") or page_url, source=source, location="; ".join(n for n in loc_names if n),
        description=html_to_text(p.get("description")),
        employment_type=", ".join(emp) if isinstance(emp, list) else str(emp),
        salary=sal, date_posted=to_iso_date(p.get("datePosted")), deadline=to_iso_date(p.get("validThrough")),
        remote=remote, country_hint=country if len(country) == 2 else "")


def _country_str(c) -> str:
    if isinstance(c, dict):
        return c.get("name", "")
    return c or ""


class CareerPageCollector(BaseCollector):
    name = "career_pages"

    def collect(self) -> Iterable[RawJob]:
        for url in self.config.get("urls", []):
            try:
                page = self.http.get(url, check_robots=True, expect_json=False)
            except SourceError as exc:
                self.warn(str(exc))
                continue
            posts = extract_jobpostings(page)
            if not posts:
                self.warn(f"no JobPosting data found on {url}")
            for p in posts:
                yield jobposting_to_raw(p, url, f"Career page ({url.split('/')[2]})")


class RssCollector(BaseCollector):
    name = "rss"

    def collect(self) -> Iterable[RawJob]:
        for feed in self.config.get("feeds", []):
            url = feed["url"] if isinstance(feed, dict) else feed
            company = feed.get("company", "") if isinstance(feed, dict) else ""
            try:
                text = self.http.get(url, check_robots=True, expect_json=False)
                root = ET.fromstring(text.encode("utf-8"))
            except (SourceError, ET.ParseError) as exc:
                self.warn(f"{url}: {exc}")
                continue
            yield from parse_feed(root, company, url)


def parse_feed(root, company: str, url: str) -> Iterable[RawJob]:
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = root.findall(".//item") or root.findall(".//a:entry", ns)
    for it in items:
        def t(tag):
            el = it.find(tag) if not tag.startswith("a:") else it.find(tag, ns)
            return (el.text or "").strip() if el is not None and el.text else ""
        link = t("link")
        if not link:
            el = it.find("a:link", ns)
            link = el.get("href", "") if el is not None else ""
        yield RawJob(title=t("title") or t("a:title"), company=company or t("author"),
                     url=link, source=f"RSS ({url.split('/')[2]})",
                     description=html_to_text(t("description") or t("a:summary") or t("a:content")),
                     date_posted=to_iso_date(t("pubDate") or t("a:updated")))
