"""Robotics Job Hunter - one search run.

    python main.py              # normal run (used by GitHub Actions)
    python main.py --sample     # offline run on tests/fixtures/sample_raw_jobs.json
    python main.py --force      # ignore each source's min_interval_hours
    python main.py --only arbeitnow,greenhouse
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import traceback
from datetime import datetime, timezone

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from application_assistant.generator import build_pack, write_docx  # noqa: E402
from collectors.base import HttpClient, RawJob, SourceError  # noqa: E402
from collectors.registry import COLLECTORS  # noqa: E402
from dashboard.export import export  # noqa: E402
from database.excel import build_workbook  # noqa: E402
from database.store import JobStore  # noqa: E402
from matching.scorer import score_job  # noqa: E402

log = logging.getLogger("job_hunter")
RAW_FIELDS = set(RawJob.__dataclass_fields__)


def load_yaml(path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def setup_logging(logs_dir):
    os.makedirs(logs_dir, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(os.path.join(logs_dir, "last_run.log"), mode="w")):
        h.setFormatter(fmt)
        root.addHandler(h)


def hours_since(stamp: str, now: datetime) -> float:
    try:
        t = datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        return (now - t).total_seconds() / 3600
    except (TypeError, ValueError):
        return 1e9


def collect_all(settings, state, now, *, sample_path=None, force=False, only=None):
    """Run every enabled, due collector. Returns (raw jobs with source_key, ok source names, errors)."""
    if sample_path:
        raw = load_json(sample_path, [])
        for r in raw:
            r.setdefault("source_key", "sample")
        state["sample"] = {"enabled": True, "last_status": "ok", "jobs_found": len(raw),
                           "last_run": now.strftime("%Y-%m-%d %H:%M"), "error": "", "warnings": []}
        return raw, {"sample"}, []
    http = HttpClient(settings)
    results, ok, errors = [], set(), []
    for name, cls in COLLECTORS.items():
        cfg = (settings.get("sources") or {}).get(name, {})
        st = state.setdefault(name, {})
        st["enabled"] = bool(cfg.get("enabled"))
        if not cfg.get("enabled") or (only and name not in only):
            continue
        collector = cls(cfg, settings, http)
        missing = collector.missing_credentials()
        if missing:
            st.update(last_status="needs credentials", error="Add GitHub secrets: " + ", ".join(missing))
            continue
        due_in = cfg.get("min_interval_hours", 1) - hours_since(st.get("last_success", ""), now)
        if due_in > 0.05 and not force:
            log.info("[%s] skipped, next due in %.1f h", name, due_in)
            st["last_status"] = st.get("last_status") if st.get("last_status") in ("ok", "partial") else "waiting"
            continue
        started = time.monotonic()
        found = []
        try:
            for job in collector.collect():
                if job.title and job.url:
                    d = job.to_dict()
                    d["source_key"] = name
                    found.append(d)
            status = "partial" if collector.warnings else "ok"
            if collector.warnings and not found:
                status = "failed"
            err = ""
        except SourceError as exc:
            status, err = "failed", str(exc)
        except Exception as exc:  # noqa: BLE001 - one broken source must not stop the run
            status, err = "failed", f"{exc.__class__.__name__}: {exc}"
            log.error("[%s] crashed:\n%s", name, traceback.format_exc())
        stamp = now.strftime("%Y-%m-%d %H:%M")
        st.update(last_run=stamp, last_status=status, jobs_found=len(found), error=err,
                  warnings=collector.warnings[:15], seconds=round(time.monotonic() - started, 1))
        if status in ("ok", "partial"):
            st["last_success"] = stamp
            ok.add(name)
        if err:
            errors.append(f"{name}: {err}")
        for w in collector.warnings[:5]:
            errors.append(f"{name}: {w}")
        log.info("[%s] %s - %d jobs", name, status, len(found))
        results.extend(found)
    return results, ok, errors


def run(args) -> int:
    data_dir = os.path.abspath(args.data_dir)
    docs_dir = os.path.abspath(args.docs_dir)
    setup_logging(os.path.join(ROOT, "logs"))
    now = datetime.now(timezone.utc)
    settings = load_yaml(os.path.join(ROOT, "config", "settings.yaml"))
    profile = load_yaml(os.path.join(ROOT, "config", "profile.yaml"))
    sc = settings["scoring"]
    state_path = os.path.join(data_dir, "source_state.json")
    hist_path = os.path.join(data_dir, "run_history.json")
    state, history = load_json(state_path, {}), load_json(hist_path, [])
    run_info = {"started": now.strftime("%Y-%m-%d %H:%M"), "ok": False, "errors": []}

    try:
        raw, ok_sources, errors = collect_all(
            settings, state, now, force=args.force,
            sample_path=os.path.join(ROOT, "tests", "fixtures", "sample_raw_jobs.json") if args.sample else None,
            only=set(args.only.split(",")) if args.only else None)
        run_info["errors"] = errors
        store = JobStore(os.path.join(data_dir, "jobs.json"))

        # re-score stored jobs so profile/scoring changes apply to everything
        for rec in store.jobs.values():
            base = {k: rec.get(k) for k in RAW_FIELDS if k in rec}
            if base.get("title"):
                rec.update(score_job(base, profile, settings))

        kept = rejected = 0
        for r in raw:
            scored = score_job(r, profile, settings)
            if scored["robotics_relevance"] < sc["min_robotics_relevance"] or scored["match_score"] < sc["min_score_to_store"]:
                rejected += 1
                continue
            job = {**{k: r.get(k, "") for k in RAW_FIELDS}, "source_key": r.get("source_key", ""), **scored}
            store.upsert(job, now)
            kept += 1
        store.mark_checked_sources(ok_sources, now, sc["stale_after_days"])

        # application packs
        jobs = list(store.jobs.values())
        packs_dir = os.path.join(docs_dir, "applications")
        packs = 0
        for j in jobs:
            if j.get("match_score", 0) >= sc["assistant_threshold"] and j.get("status") != "stale":
                pack = build_pack(j, profile)
                docx = write_docx(j, pack, packs_dir)
                if docx:
                    pack["docx"] = "applications/" + os.path.basename(docx)
                j["assistant"] = pack
                packs += 1
            else:
                j.pop("assistant", None)
        keep_docs = {os.path.basename(j["assistant"].get("docx", "")) for j in jobs if j.get("assistant")}
        if os.path.isdir(packs_dir):
            for f in os.listdir(packs_dir):
                if f.endswith(".docx") and f not in keep_docs:
                    os.remove(os.path.join(packs_dir, f))
        store.save()

        excel_info = build_workbook(jobs, os.path.join(docs_dir, "robotics_jobs.xlsx"), sc["high_match_threshold"], now)
        stats = dict(store.stats, collected=len(raw), kept=kept, filtered_out=rejected, packs=packs,
                     total=len(store.jobs), tracker_added=excel_info["tracker_added"])
        run_info.update(ok=bool(ok_sources) or not raw and not errors, stats=stats)
        log.info("run stats: %s", stats)
    except Exception as exc:  # noqa: BLE001
        log.error("run failed:\n%s", traceback.format_exc())
        run_info["errors"].append(f"pipeline: {exc.__class__.__name__}: {exc}")
        run_info["ok"] = False
        jobs, excel_info = None, None

    run_info["finished"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    history = (history + [run_info])[-200:]
    save_json(state_path, state)
    save_json(hist_path, history)
    if jobs is not None:
        export(jobs, excel_info, run_info, state, history, settings, docs_dir, now)
    return 0 if jobs is not None else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Robotics Job Hunter")
    p.add_argument("--sample", action="store_true", help="use offline sample data")
    p.add_argument("--force", action="store_true", help="ignore min_interval_hours")
    p.add_argument("--only", help="comma-separated source names")
    p.add_argument("--data-dir", default=os.path.join(ROOT, "data"))
    p.add_argument("--docs-dir", default=os.path.join(ROOT, "docs"))
    return run(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
