"""Static JSON for the GitHub Pages dashboard (docs/data/*.json)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

SLIM_DROP = {"content_hash", "extra", "country_hint", "score_breakdown_raw"}


def next_run(cron: str, now: datetime) -> str:
    """Next fire time for simple crons like 'M * * * *' or 'M */H * * *' (UTC)."""
    try:
        minute, hour = cron.split()[:2]
        minute = int(minute)
        step = int(hour[2:]) if hour.startswith("*/") else (1 if hour == "*" else None)
        t = now.replace(second=0, microsecond=0)
        for i in range(0, 60 * 48):
            c = t + timedelta(minutes=i + 1)
            if c.minute != minute:
                continue
            if step is None and c.hour != int(hour):
                continue
            if step and c.hour % step:
                continue
            return c.strftime("%Y-%m-%d %H:%M")
    except (ValueError, IndexError):
        pass
    return ""


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def export(jobs: list[dict], excel_info: dict, run: dict, source_state: dict, history: list[dict],
           settings: dict, docs_dir: str, now: datetime) -> None:
    high = settings["scoring"]["high_match_threshold"]
    cutoff = (now - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
    active = [j for j in jobs if j.get("status") != "stale"]
    slim = []
    for j in jobs:
        s = {k: v for k, v in j.items() if k not in SLIM_DROP}
        s["description"] = (j.get("description") or "")[:8000]
        slim.append(s)
    slim.sort(key=lambda j: j.get("date_discovered", ""), reverse=True)

    status_counts = excel_info.get("tracker_status", {})
    submitted = sum(v for k, v in status_counts.items() if k in ("Applied", "Interview", "Rejected", "Offer received"))
    last_success = next((h["finished"] for h in reversed(history) if h.get("ok")), "")
    errors = []
    for h in reversed(history[-20:]):
        for e in h.get("errors", []):
            errors.append({"time": h["finished"], "message": e})
    summary = {
        "generated": now.strftime("%Y-%m-%d %H:%M"),
        "overview": {
            "total": len(jobs),
            "active": len(active),
            "new_24h": sum(1 for j in jobs if j.get("date_discovered", "") >= cutoff),
            "high_match": sum(1 for j in active if j.get("match_score", 0) >= high),
            "india": sum(1 for j in active if j.get("region") == "India"),
            "international": sum(1 for j in active if j.get("region") != "India"),
            "applications": submitted,
        },
        "high_match_threshold": high,
        "tracker": [{k: (str(v) if v is not None else "") for k, v in r.items()} for r in excel_info.get("tracker_rows", [])],
        "skill_gaps": excel_info.get("skill_gaps", []),
        "status": {
            "last_run": run.get("finished"),
            "last_run_ok": run.get("ok"),
            "last_successful_search": last_success,
            "next_scheduled_search": next_run(settings.get("schedule_cron", "17 * * * *"), now),
            "schedule_cron": settings.get("schedule_cron"),
            "active_sources": sum(1 for s in source_state.values() if s.get("enabled") and s.get("last_status") in ("ok", "partial")),
            "sources": source_state,
            "recent_errors": errors[:25],
            "last_run_stats": run.get("stats", {}),
        },
    }
    _write(os.path.join(docs_dir, "data", "jobs.json"), {"jobs": slim})
    _write(os.path.join(docs_dir, "data", "summary.json"), summary)
