"""Master job store (data/jobs.json) with duplicate detection.

A job's ID comes from its normalised company + title + city, so the same
advert found on two sources (or re-posted with a new URL) is one record.
The original URL is also indexed. Existing records keep their discovery
date; changed content updates the record and `last_updated`."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone

_COMPANY_SUFFIX = re.compile(r"\b(gmbh|ag|se|bv|b\.v\.|nv|ltd|limited|inc|llc|plc|pvt|private|corp|corporation|co|kg|sas|ab|as|oy|kk)\b\.?", re.I)
_GENDER_TAG = re.compile(r"\((m|w|f|d|x|all genders?)\s*/\s*(m|w|f|d|x)(\s*/\s*(m|w|f|d|x))?\)|\b(m/w/d|m/f/d|w/m/d|f/m/x)\b", re.I)


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def norm_company(c: str) -> str:
    return norm(_COMPANY_SUFFIX.sub(" ", c or ""))


def norm_title(t: str) -> str:
    return norm(_GENDER_TAG.sub(" ", t or ""))


def norm_city(loc: str) -> str:
    first = re.split(r"[,;/|(]", loc or "")[0]
    return norm(first)


def job_id(company: str, title: str, location: str) -> str:
    key = f"{norm_company(company)}|{norm_title(title)}|{norm_city(location)}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def norm_url(url: str) -> str:
    url = re.sub(r"[?#].*$", "", (url or "").strip().lower())
    return url.rstrip("/")


def content_hash(job: dict) -> str:
    parts = [job.get(k, "") for k in ("title", "description", "salary", "deadline", "employment_type", "location")]
    return hashlib.sha1("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:16]


class JobStore:
    def __init__(self, path: str):
        self.path = path
        self.jobs: dict[str, dict] = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.jobs = {j["id"]: j for j in json.load(fh).get("jobs", [])}
        self._url_index = {norm_url(j.get("url", "")): jid for jid, j in self.jobs.items() if j.get("url")}
        self.stats = {"new": 0, "updated": 0, "unchanged": 0, "duplicates_in_run": 0}
        self._seen_this_run: set[str] = set()

    def upsert(self, job: dict, now: datetime) -> str:
        """Insert or update. Returns 'new', 'updated', 'unchanged' or 'duplicate'."""
        today = now.strftime("%Y-%m-%d %H:%M")
        jid = job_id(job["company"], job["title"], job.get("location", ""))
        existing_id = jid if jid in self.jobs else self._url_index.get(norm_url(job.get("url", "")))
        if existing_id in self._seen_this_run:
            self.stats["duplicates_in_run"] += 1
            rec = self.jobs[existing_id]
            if job.get("source") and job["source"] not in rec.get("also_seen_on", []) and job["source"] != rec.get("source"):
                rec.setdefault("also_seen_on", []).append(job["source"])
            return "duplicate"
        h = content_hash(job)
        if existing_id:
            rec = self.jobs[existing_id]
            self._seen_this_run.add(existing_id)
            rec["last_checked"] = today
            rec["last_seen"] = today
            rec["status"] = "active"
            if rec.get("content_hash") != h or rec.get("match_score") != job.get("match_score"):
                keep = {k: rec[k] for k in ("id", "date_discovered", "also_seen_on") if k in rec}
                rec.clear()
                rec.update(job)
                rec.update(keep)
                rec.update({"content_hash": h, "last_updated": today, "last_checked": today,
                            "last_seen": today, "status": "active"})
                self.stats["updated"] += 1
                return "updated"
            self.stats["unchanged"] += 1
            return "unchanged"
        rec = dict(job)
        rec.update({"id": jid, "date_discovered": today, "last_checked": today, "last_seen": today,
                    "last_updated": today, "content_hash": h, "status": "active"})
        self.jobs[jid] = rec
        self._seen_this_run.add(jid)
        if job.get("url"):
            self._url_index[norm_url(job["url"])] = jid
        self.stats["new"] += 1
        return "new"

    def mark_checked_sources(self, sources_ok: set[str], now: datetime, stale_days: int) -> None:
        """Jobs from sources that ran successfully but no longer list them
        get marked stale after `stale_days` (never deleted: the tracker
        may reference them)."""
        cutoff = now - timedelta(days=stale_days)
        for rec in self.jobs.values():
            src_key = rec.get("source_key", "")
            if src_key in sources_ok:
                rec["last_checked"] = now.strftime("%Y-%m-%d %H:%M")
            try:
                seen = datetime.strptime(rec.get("last_seen", ""), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if seen < cutoff:
                rec["status"] = "stale"

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        data = {"jobs": sorted(self.jobs.values(), key=lambda j: j.get("date_discovered", ""), reverse=True)}
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)                 # atomic: a crash never leaves half a file
