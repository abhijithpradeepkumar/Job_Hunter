import json
import os
from datetime import datetime, timedelta, timezone

from openpyxl import load_workbook

import main
from database.excel import build_workbook
from database.store import JobStore, job_id

NOW = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)


def _job(**kw):
    base = {"title": "Robotics Engineer (m/w/d)", "company": "ACME GmbH", "location": "Berlin, Germany",
            "url": "https://a/1", "description": "ROS 2", "match_score": 85, "region": "International",
            "robotics_relevance": 25, "missing_skills": ["c++"], "learning_skills": []}
    base.update(kw)
    return base


def test_duplicates_are_merged_and_dates_kept(tmp_path):
    s = JobStore(str(tmp_path / "jobs.json"))
    assert s.upsert(_job(), NOW) == "new"
    assert s.upsert(_job(company="ACME", title="Robotics Engineer", url="https://other/2"), NOW) == "duplicate"
    s.save()
    s2 = JobStore(str(tmp_path / "jobs.json"))
    later = NOW + timedelta(hours=1)
    assert s2.upsert(_job(), later) == "unchanged"
    assert s2.upsert(_job(description="ROS 2 and SLAM"), later + timedelta(hours=1)) == "duplicate"
    s3 = JobStore(str(tmp_path / "jobs.json"))
    assert s3.upsert(_job(description="ROS 2 and SLAM, new text"), later) == "updated"
    rec = s3.jobs[job_id("ACME GmbH", "Robotics Engineer (m/w/d)", "Berlin")]
    assert rec["date_discovered"] == NOW.strftime("%Y-%m-%d %H:%M")


def test_same_url_counts_as_duplicate(tmp_path):
    s = JobStore(str(tmp_path / "jobs.json"))
    s.upsert(_job(), NOW)
    s.save()
    s2 = JobStore(str(tmp_path / "jobs.json"))
    assert s2.upsert(_job(title="Robotics Engineer II", url="https://a/1?utm=x"), NOW) == "updated"
    assert len(s2.jobs) == 1


def test_excel_preserves_user_entries(tmp_path):
    path = str(tmp_path / "robotics_jobs.xlsx")
    j = dict(_job(), id="abc123", status="active")
    build_workbook([j], path, 80, NOW)
    wb = load_workbook(path)
    ws = wb["ALL JOBS"]
    headers = [c.value for c in ws[2]]
    ws.cell(row=3, column=headers.index("My Status") + 1, value="Applied")
    ws.cell(row=3, column=headers.index("My Notes") + 1, value="Spoke to recruiter")
    tr = wb["APPLICATION TRACKER"]
    tr.append(["manual1", "Other Co", "ROS Dev", "Pune", "https://o", "2026-12-01", "Interview", "2026-12-20", "my note"])
    wb.save(path)

    info = build_workbook([dict(j, match_score=90)], path, 80, NOW)      # automated update
    wb = load_workbook(path)
    ws = wb["ALL JOBS"]
    headers = [c.value for c in ws[2]]
    assert ws.cell(row=3, column=headers.index("My Status") + 1).value == "Applied"
    assert ws.cell(row=3, column=headers.index("My Notes") + 1).value == "Spoke to recruiter"
    assert ws.cell(row=3, column=headers.index("Match %") + 1).value == 90
    rows = [[c.value for c in r] for r in wb["APPLICATION TRACKER"].iter_rows(min_row=3)]
    assert any(r[0] == "manual1" and r[8] == "my note" for r in rows)       # manual row untouched
    assert any(r[0] == "abc123" and r[6] == "Applied" for r in rows)        # auto-added from My Status
    assert info["tracker_status"].get("Interview") == 1
    for name in ("ALL JOBS", "HIGH MATCH", "INDIA", "INTERNATIONAL", "APPLICATION TRACKER", "SKILL GAPS"):
        assert name in wb.sheetnames
    assert ws.freeze_panes == "B3" and ws.auto_filter.ref
    assert ws.cell(row=3, column=headers.index("Apply URL") + 1).hyperlink.target == "https://a/1"
    build_workbook([dict(j, match_score=90)], path, 80, NOW)                # 3rd run: no duplicate tracker rows
    rows = [r for r in load_workbook(path)["APPLICATION TRACKER"].iter_rows(min_row=3, values_only=True)]
    assert sum(1 for r in rows if r[0] == "abc123") == 1


def test_formula_text_is_not_executed(tmp_path):
    path = str(tmp_path / "x.xlsx")
    build_workbook([dict(_job(title="=HYPERLINK(\"evil\")"), id="f1", status="active")], path, 80, NOW)
    ws = load_workbook(path)["ALL JOBS"]
    headers = [c.value for c in ws[2]]
    assert ws.cell(row=3, column=headers.index("Title") + 1).data_type == "s"


def test_full_sample_run(tmp_path):
    rc = main.main(["--sample", "--data-dir", str(tmp_path / "data"), "--docs-dir", str(tmp_path / "docs")])
    assert rc == 0
    summary = json.load(open(tmp_path / "docs" / "data" / "summary.json"))
    jobs = json.load(open(tmp_path / "docs" / "data" / "jobs.json"))["jobs"]
    assert summary["overview"]["total"] == len(jobs) == 9          # 11 raw - 1 duplicate - 1 web dev
    assert not any("Frontend" in j["title"] for j in jobs)
    packs = [j for j in jobs if j.get("assistant")]
    assert packs and all(p["assistant"]["apply_url"] for p in packs)
    for p in packs:                                                # never claim missing skills
        letter = p["assistant"]["cover_letter"].lower()
        assert not any(f" {s}," in letter or f" {s}." in letter for s in p["missing_skills"] if len(s) > 3)
    assert os.path.exists(tmp_path / "docs" / "robotics_jobs.xlsx")
    rc = main.main(["--sample", "--data-dir", str(tmp_path / "data"), "--docs-dir", str(tmp_path / "docs")])
    hist = json.load(open(tmp_path / "data" / "run_history.json"))
    assert hist[-1]["stats"]["new"] == 0 and hist[-1]["stats"]["unchanged"] == 9
