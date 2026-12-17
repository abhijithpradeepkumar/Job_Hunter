"""robotics_jobs.xlsx builder.

The workbook is rebuilt from data/jobs.json on every run, but anything
you type is read back first and kept:
  * ALL JOBS: the 'My Status' and 'My Notes' columns (matched by Job ID)
  * APPLICATION TRACKER: every row and every column, untouched
Setting 'My Status' on ALL JOBS (e.g. 'Applied') adds that job to the
tracker if it isn't there yet. Existing tracker rows are never edited."""
from __future__ import annotations

import os
from collections import Counter, defaultdict
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from matching.scorer import PREP

STATUSES = ["Saved", "To apply", "Applied", "Interview", "Rejected", "Offer received"]
USER_COLS = ["My Status", "My Notes"]
TRACKER_COLS = ["Job ID", "Company", "Position", "Location", "Apply URL", "Application Date",
                "Status", "Follow-up Date", "Notes"]

# (header, job key or callable, width)
JOB_COLS = [
    ("Job ID", "id", 13), ("Match %", "match_score", 9), ("Recommendation", "recommendation", 22),
    ("Title", "title", 40), ("Company", "company", 24), ("Location", "location", 24),
    ("Country", "country", 14), ("Region", "region", 12), ("Category", "category", 26),
    ("Flags", lambda j: ", ".join(j.get("flags", [])), 22), ("Sponsorship", "sponsorship", 26),
    ("Relocation", "relocation", 11), ("Intl applicants", "international_applicants", 13),
    ("Work authorisation required", "work_authorisation_required", 14),
    ("Language", "language_requirements", 18), ("Work mode", "work_mode", 10),
    ("Experience required", "experience_required", 14), ("Employment type", "employment_type", 14),
    ("Salary", "salary", 18), ("Date posted", "date_posted", 12), ("Deadline", "deadline", 12),
    ("Apply URL", "url", 16), ("Source", "source", 18), ("Date discovered", "date_discovered", 16),
    ("Last checked", "last_checked", 16), ("Status (listing)", "status", 10),
    ("Required skills", lambda j: ", ".join(j.get("required_skills", [])), 30),
    ("Missing skills", lambda j: ", ".join(j.get("missing_skills", [])), 26),
    ("Why it matches", lambda j: " ".join(j.get("why_match", [])), 40),
    ("Experience gaps", lambda j: " ".join(j.get("experience_gaps", [])), 30),
    ("Preparation", lambda j: " | ".join(j.get("preparation", [])), 40),
    ("Description", lambda j: (j.get("description") or "")[:4000], 60),
]
VIEW_HEADERS = ["Job ID", "Match %", "Recommendation", "Title", "Company", "Location", "Country",
                "Category", "Flags", "Sponsorship", "Relocation", "Language", "Work mode",
                "Experience required", "Salary", "Date posted", "Deadline", "Apply URL", "Missing skills",
                "Date discovered"]

HEADER_FILL = PatternFill("solid", fgColor="0B1F33")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=12, color="0B1F33")
GREEN = PatternFill("solid", fgColor="C6EFCE")
AMBER = PatternFill("solid", fgColor="FFEB9C")


def _clean(value):
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
        if value.startswith("="):
            value = "'" + value                  # never let job text become a formula
    return value


def _find_header(ws, must_have: str) -> tuple[int, list[str]] | tuple[None, None]:
    for r in range(1, 6):
        row = [str(c.value).strip() if c.value is not None else "" for c in ws[r]]
        if must_have in row:
            return r, row
    return None, None


def read_user_data(path: str) -> dict:
    """Pull everything the user typed from an existing workbook."""
    out = {"job_user": {}, "tracker_headers": TRACKER_COLS[:], "tracker_rows": []}
    if not os.path.exists(path):
        return out
    wb = load_workbook(path)
    if "ALL JOBS" in wb.sheetnames:
        ws = wb["ALL JOBS"]
        hr, headers = _find_header(ws, "Job ID")
        if hr:
            idx = {h: i for i, h in enumerate(headers)}
            for row in ws.iter_rows(min_row=hr + 1, values_only=True):
                jid = row[idx["Job ID"]] if idx.get("Job ID") is not None else None
                if not jid:
                    continue
                vals = {c: row[idx[c]] for c in USER_COLS if c in idx and row[idx[c]] not in (None, "")}
                if vals:
                    out["job_user"][str(jid)] = vals
    if "APPLICATION TRACKER" in wb.sheetnames:
        ws = wb["APPLICATION TRACKER"]
        hr, headers = _find_header(ws, "Company")
        if hr:
            headers = [h for h in headers]
            while headers and not headers[-1]:
                headers.pop()
            out["tracker_headers"] = headers + [c for c in TRACKER_COLS if c not in headers]
            for row in ws.iter_rows(min_row=hr + 1, values_only=True):
                if any(v not in (None, "") for v in row[:len(headers)]):
                    out["tracker_rows"].append({h: row[i] for i, h in enumerate(headers) if h and i < len(row)})
    return out


def _title_row(ws, text: str, updated: str, ncols: int) -> None:
    ws.cell(row=1, column=1, value=f"{text}  |  Last updated: {updated} UTC").font = TITLE_FONT


def _write_table(ws, headers, rows, widths, url_col=None, score_col=None):
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=c, value=h)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = widths.get(h, 16)
    for r, row in enumerate(rows, 3):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=_clean(val))
            cell.alignment = Alignment(vertical="top", wrap_text=False)
            if url_col and c == url_col and isinstance(val, str) and val.startswith("http"):
                cell.value = "Open / apply"
                cell.hyperlink = val
                cell.style = "Hyperlink"
    last_col = get_column_letter(max(1, len(headers)))
    last_row = max(3, len(rows) + 2)
    ws.auto_filter.ref = f"A2:{last_col}{last_row}"
    ws.freeze_panes = "B3" if len(headers) > 4 else "A3"
    ws.row_dimensions[2].height = 30
    if score_col:
        col = get_column_letter(score_col)
        rng = f"{col}3:{col}{last_row}"
        ws.conditional_formatting.add(rng, CellIsRule(operator="greaterThanOrEqual", formula=["80"], fill=GREEN))
        ws.conditional_formatting.add(rng, CellIsRule(operator="between", formula=["65", "79"], fill=AMBER))


def _job_value(job, key):
    return key(job) if callable(key) else job.get(key, "")


def build_workbook(jobs: list[dict], path: str, high_threshold: int, now: datetime) -> dict:
    user = read_user_data(path)
    updated = now.strftime("%Y-%m-%d %H:%M")
    jobs = sorted(jobs, key=lambda j: (-(j.get("match_score") or 0), j.get("date_discovered", "")))
    wb = Workbook()

    # ---- ALL JOBS
    ws = wb.active
    ws.title = "ALL JOBS"
    _title_row(ws, "All discovered robotics jobs (edit only 'My Status' and 'My Notes')", updated, 0)
    headers = [h for h, _, _ in JOB_COLS] + USER_COLS
    widths = {h: w for h, _, w in JOB_COLS} | {"My Status": 14, "My Notes": 36}
    rows = []
    for j in jobs:
        u = user["job_user"].get(j["id"], {})
        rows.append([_job_value(j, k) for _, k, _ in JOB_COLS] + [u.get(c, "") for c in USER_COLS])
    _write_table(ws, headers, rows, widths, url_col=headers.index("Apply URL") + 1,
                 score_col=headers.index("Match %") + 1)
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    sc = get_column_letter(headers.index("My Status") + 1)
    dv.add(f"{sc}3:{sc}{max(3, len(rows) + 200)}")
    for c in range(len(JOB_COLS) + 1, len(headers) + 1):
        ws.cell(row=2, column=c).fill = PatternFill("solid", fgColor="1F6F5C")

    # ---- views
    col_of = {h: i for i, h in enumerate([h for h, _, _ in JOB_COLS])}
    key_of = {h: k for h, k, _ in JOB_COLS}

    def view(name, title, subset):
        vs = wb.create_sheet(name)
        _title_row(vs, title, updated, 0)
        vrows = [[_job_value(j, key_of[h]) for h in VIEW_HEADERS] for j in subset]
        _write_table(vs, VIEW_HEADERS, vrows, widths, url_col=VIEW_HEADERS.index("Apply URL") + 1,
                     score_col=VIEW_HEADERS.index("Match %") + 1)

    active = [j for j in jobs if j.get("status") != "stale"]
    view("HIGH MATCH", f"Jobs scoring {high_threshold}+", [j for j in active if j.get("match_score", 0) >= high_threshold])
    view("INDIA", "Indian opportunities", [j for j in active if j.get("region") == "India"])
    view("INTERNATIONAL", "International and remote opportunities", [j for j in active if j.get("region") != "India"])

    # ---- APPLICATION TRACKER (user-owned)
    ts = wb.create_sheet("APPLICATION TRACKER")
    _title_row(ts, "Your applications (never overwritten by automation)", updated, 0)
    t_headers = user["tracker_headers"]
    t_rows = list(user["tracker_rows"])
    tracked = {str(r.get("Job ID")) for r in t_rows if r.get("Job ID")}
    by_id = {j["id"]: j for j in jobs}
    added = 0
    for jid, u in user["job_user"].items():
        st = u.get("My Status")
        if st and st != "Saved" and jid not in tracked and jid in by_id:
            j = by_id[jid]
            t_rows.append({"Job ID": jid, "Company": j["company"], "Position": j["title"],
                           "Location": j.get("location", ""), "Apply URL": j.get("url", ""),
                           "Status": st, "Application Date": now.strftime("%Y-%m-%d") if st == "Applied" else "",
                           "Notes": u.get("My Notes", "")})
            added += 1
    _write_table(ts, t_headers, [[r.get(h, "") for h in t_headers] for r in t_rows],
                 {"Job ID": 13, "Company": 24, "Position": 40, "Location": 20, "Apply URL": 16,
                  "Application Date": 15, "Status": 14, "Follow-up Date": 15, "Notes": 50},
                 url_col=t_headers.index("Apply URL") + 1 if "Apply URL" in t_headers else None)
    if "Status" in t_headers:
        dv2 = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
        ts.add_data_validation(dv2)
        c = get_column_letter(t_headers.index("Status") + 1)
        dv2.add(f"{c}3:{c}500")

    # ---- SKILL GAPS
    gs = wb.create_sheet("SKILL GAPS")
    _title_row(gs, "Skills employers ask for that are not in your profile", updated, 0)
    counts, companies, scores = Counter(), defaultdict(set), defaultdict(list)
    relevant = [j for j in active if j.get("robotics_relevance", 0) >= 10]
    for j in relevant:
        for s in j.get("missing_skills", []) + j.get("learning_skills", []):
            counts[s] += 1
            companies[s].add(j["company"])
            scores[s].append(j.get("match_score", 0))
    g_headers = ["Skill", "Jobs asking", "% of robotics jobs", "Avg match of those jobs", "Example companies", "How to prepare"]
    g_rows = [[s, n, round(100 * n / max(1, len(relevant)), 1), round(sum(scores[s]) / n),
               ", ".join(sorted(companies[s])[:6]), PREP.get(s, "")] for s, n in counts.most_common(60)]
    _write_table(gs, g_headers, g_rows, {"Skill": 22, "Jobs asking": 12, "% of robotics jobs": 12,
                                         "Avg match of those jobs": 12, "Example companies": 50, "How to prepare": 80})

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp.xlsx"
    wb.save(tmp)
    os.replace(tmp, path)
    tracker_status = Counter(str(r.get("Status") or "").strip() for r in t_rows)
    return {"tracker_rows": t_rows, "tracker_status": dict(tracker_status), "tracker_added": added,
            "skill_gaps": [{"skill": r[0], "count": r[1], "pct": r[2], "tip": r[5]} for r in g_rows[:25]],
            "user_job_status": {k: v.get("My Status") for k, v in user["job_user"].items() if v.get("My Status")}}
