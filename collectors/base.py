"""Shared pieces for every job source: the raw job shape, the HTTP client
(retries, rate limiting, robots.txt) and the collector base class."""
from __future__ import annotations

import html
import logging
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger("collectors")


@dataclass
class RawJob:
    """A job as a collector found it, before scoring."""
    title: str
    company: str
    url: str
    source: str
    location: str = ""
    description: str = ""
    employment_type: str = ""
    salary: str = ""
    date_posted: str = ""          # ISO date (YYYY-MM-DD) when known
    deadline: str = ""
    remote: bool | None = None
    country_hint: str = ""         # ISO-2 code if the source tells us
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class SourceError(Exception):
    """A collector failed in a way worth reporting (not a crash)."""


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def html_to_text(raw: str | None) -> str:
    """Turn HTML (possibly entity-escaped) into readable plain text."""
    if not raw:
        return ""
    text = html.unescape(raw)
    if "&lt;" in text or "&gt;" in text:          # double-escaped (Greenhouse)
        text = html.unescape(text)
    text = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", text)
    text = re.sub(r"(?i)<\s*li[^>]*>", "\n• ", text)
    text = _TAG_RE.sub(" ", text)
    if "&" in text:
        text = html.unescape(text)                 # entities left over from double escaping
    text = _WS_RE.sub(" ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def to_iso_date(value) -> str:
    """Accept unix seconds/ms, ISO strings or RFC dates; return YYYY-MM-DD."""
    if value in (None, ""):
        return ""
    try:
        if isinstance(value, (int, float)):
            ts = value / 1000 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        s = str(value).strip()
        if re.fullmatch(r"\d{10,13}", s):
            return to_iso_date(int(s))
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(s).date().isoformat()
    except Exception:  # noqa: BLE001 - a bad date must never kill a run
        return ""


class HttpClient:
    """requests.Session with retry/backoff on 429/5xx, Retry-After support,
    a polite delay per host and a robots.txt check for HTML pages."""

    def __init__(self, settings: dict):
        http = settings.get("http", {})
        self.timeout = http.get("timeout_seconds", 25)
        self.delay = http.get("delay_between_requests_seconds", 1.0)
        self.user_agent = http.get("user_agent", "RoboticsJobHunter/1.0")
        retry = Retry(
            total=http.get("retries", 3),
            backoff_factor=http.get("backoff_factor", 2),
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        self.session = requests.Session()
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({"User-Agent": self.user_agent,
                                     "Accept": "application/json, text/html;q=0.9, */*;q=0.8"})
        self._last_call: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.request_count = 0

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        wait = self.delay - (time.monotonic() - self._last_call.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        self._last_call[host] = time.monotonic()

    def allowed_by_robots(self, url: str) -> bool:
        parts = urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                resp = self.session.get(base + "/robots.txt", timeout=self.timeout)
                if resp.status_code >= 400:
                    rp = None                      # no robots.txt -> allowed
                else:
                    rp.parse(resp.text.splitlines())
            except requests.RequestException:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def get(self, url: str, *, params: dict | None = None, check_robots: bool = False,
            expect_json: bool = True):
        if check_robots and not self.allowed_by_robots(url):
            raise SourceError(f"robots.txt disallows {url}")
        self._throttle(url)
        self.request_count += 1
        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise SourceError(f"network error for {url}: {exc.__class__.__name__}") from exc
        if resp.status_code == 404:
            raise SourceError(f"404 not found: {url}")
        if resp.status_code in (401, 403):
            raise SourceError(f"HTTP {resp.status_code} (check credentials / access): {url}")
        if resp.status_code >= 400:
            raise SourceError(f"HTTP {resp.status_code} for {url}")
        if not expect_json:
            return resp.text
        try:
            return resp.json()
        except ValueError as exc:
            raise SourceError(f"invalid JSON from {url}") from exc


class BaseCollector:
    """Subclass, set `name`, implement `collect()`. Register the class in
    collectors/registry.py and add a block under `sources:` in settings."""

    name = "base"
    needs_credentials: tuple[str, ...] = ()

    def __init__(self, config: dict, settings: dict, http: HttpClient):
        self.config = config or {}
        self.settings = settings
        self.http = http
        self.warnings: list[str] = []

    def missing_credentials(self) -> list[str]:
        import os
        return [k for k in self.needs_credentials if not os.environ.get(k)]

    def collect(self) -> Iterable[RawJob]:  # pragma: no cover - abstract
        raise NotImplementedError

    def warn(self, msg: str) -> None:
        log.warning("[%s] %s", self.name, msg)
        self.warnings.append(msg)
