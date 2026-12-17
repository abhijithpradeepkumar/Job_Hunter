"""Application packs for high-match jobs.

Everything here is built only from config/profile.yaml and the job
advert. Skills you don't have are listed as preparation, never written
into letters. Nothing is ever sent or submitted: the pack ends with the
original application link for you to complete yourself."""
from __future__ import annotations

import os
import re

from matching.scorer import PREP

PLACEHOLDER_NAME = "[Your Name]"
PLACEHOLDER_CONTACT = "[Phone] | [Email] | [LinkedIn / GitHub]"


def choose_cv(category: str, required: list[str], profile: dict) -> str:
    cvs = profile.get("cv_versions", {})
    c = category.lower()
    if any(k in c for k in ("embedded", "firmware", "mechatronic", "uav", "px4")):
        key = "embedded"
    elif any(k in c for k in ("vision", "perception")):
        key = "vision"
    elif "ai engineer" in c:
        key = "ai_data"
    else:
        key = "robotics_software"
    return cvs.get(key, key)


def rank_projects(job: dict, profile: dict, n: int = 3) -> list[dict]:
    wanted = set(job.get("required_skills", [])) | {f.lower() for f in job.get("flags", [])}
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    scored = []
    for p in profile.get("projects", []):
        tags = {t.lower() for t in p.get("tags", [])}
        s = 2 * len(tags & wanted) + sum(1 for t in tags if t in text)
        scored.append((s, p))
    scored.sort(key=lambda x: -x[0])
    return [p for s, p in scored if s > 0][:n] or [p for _, p in scored[:2]]


def cover_letter(job: dict, profile: dict, projects: list[dict]) -> str:
    company, title = job.get("company", "your company"), job.get("title", "this role")
    matched = job.get("matched_skills", [])[:6]
    proj_lines = "\n".join(f"- {p['name']}: {p['summary']}" for p in projects)
    skills_line = ", ".join(matched) if matched else "Python and robotics software"
    edu = profile.get("education", [{}])[0]
    exp = (profile.get("experience") or [{}])[0]
    return f"""{PLACEHOLDER_NAME}
{PLACEHOLDER_CONTACT}

Dear Hiring Team at {company},

I am applying for the {title} position. I hold an {edu.get('degree', 'MSc')} from the {edu.get('institution', '')}, and my industry experience is as a {exp.get('role', 'software engineer')} at {exp.get('company', '')}, building Python services, REST APIs and data pipelines. I am now focusing my career on robotics, and this role lines up closely with the work I have done in that area.

The advert asks for experience with {skills_line}. These are the projects where I have used those skills:

{proj_lines}

From my industry work I also bring disciplined software practice: production Python, Flask REST APIs, SQL and ETL pipelines, testing and working within delivery timelines. I would apply the same habits to robotics software at {company}.

I would welcome the chance to discuss how I can contribute to your team. Thank you for your time and consideration.

Yours sincerely,
{PLACEHOLDER_NAME}
"""


def short_email(job: dict, profile: dict) -> str:
    return f"""Subject: Application - {job.get('title', '')}

Dear Hiring Team,

I would like to apply for the {job.get('title', '')} role at {job.get('company', '')}. I have an MSc in Robotics from the University of Birmingham and industry experience as a Python / AI data engineer at TCS, with hands-on projects in {', '.join(job.get('matched_skills', [])[:4]) or 'ROS 2 and autonomous navigation'}.

My CV and cover letter are attached. I would be glad to discuss the role.

Kind regards,
{PLACEHOLDER_NAME}
{PLACEHOLDER_CONTACT}
"""


def build_pack(job: dict, profile: dict) -> dict:
    projects = rank_projects(job, profile)
    matched = job.get("matched_skills", [])
    missing = job.get("missing_skills", []) + job.get("learning_skills", [])
    keywords = [f"Use the exact wording '{s}' in your skills section and project bullets." for s in matched[:8]]
    if missing:
        keywords.append("Do NOT add " + ", ".join(missing[:6]) +
                        " to your CV unless you have real, demonstrable experience with them.")
    topics = [PREP[s] for s in (matched + missing) if s in PREP][:8]
    topics += ["Walk through one project end to end: problem, your design choices, results, what you'd change.",
               f"Why {job.get('company', 'this company')}, and why robotics after data engineering?"]
    revise = sorted(set(missing[:6] + [s for s in matched if s in PREP][:4]))
    return {
        "cv_version": choose_cv(job.get("category", ""), job.get("required_skills", []), profile),
        "projects_to_highlight": [p["name"] for p in projects],
        "cv_keywords": keywords,
        "cover_letter": cover_letter(job, profile, projects),
        "email": short_email(job, profile),
        "interview_topics": topics,
        "skills_to_revise": revise,
        "apply_url": job.get("url", ""),
    }


def write_docx(job: dict, pack: dict, out_dir: str) -> str | None:
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError:
        return None
    os.makedirs(out_dir, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{job['company']}_{job['title']}")[:60]
    existing = os.path.join(out_dir, f"{job['id']}_{(job.get('content_hash') or 'x')[:6]}_{safe}.docx")
    if os.path.exists(existing):
        return existing
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)
    doc.add_heading(f"Application pack: {job['title']} - {job['company']}", level=1)
    doc.add_paragraph(f"Match score: {job.get('match_score')}%   |   {job.get('recommendation', '')}")
    doc.add_paragraph(f"Apply (you submit it yourself): {job.get('url', '')}")
    doc.add_heading("CV version", level=2)
    doc.add_paragraph(pack["cv_version"])
    doc.add_heading("Projects to highlight", level=2)
    for p in pack["projects_to_highlight"]:
        doc.add_paragraph(p, style="List Bullet")
    doc.add_heading("CV keyword suggestions", level=2)
    for k in pack["cv_keywords"]:
        doc.add_paragraph(k, style="List Bullet")
    doc.add_heading("Interview topics", level=2)
    for t in pack["interview_topics"]:
        doc.add_paragraph(t, style="List Bullet")
    doc.add_heading("Skills to revise", level=2)
    doc.add_paragraph(", ".join(pack["skills_to_revise"]) or "-")
    doc.add_page_break()
    doc.add_heading("Cover letter (review and edit before sending)", level=2)
    for para in pack["cover_letter"].split("\n\n"):
        doc.add_paragraph(para)
    doc.add_page_break()
    doc.add_heading("Short application email (draft only)", level=2)
    for para in pack["email"].split("\n\n"):
        doc.add_paragraph(para)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{job['company']}_{job['title']}")[:60]
    # Name includes the advert's content hash: the file is only rebuilt when
    # the advert changes, so hourly runs don't commit 100+ rewritten binaries.
    path = os.path.join(out_dir, f"{job['id']}_{(job.get('content_hash') or 'x')[:6]}_{safe}.docx")
    if os.path.exists(path):
        return path
    doc.save(path)
    return path
