import os

import yaml

from matching import international
from matching.geo import country_from_text
from matching.scorer import required_years, score_job

ROOT = os.path.dirname(os.path.dirname(__file__))
PROFILE = yaml.safe_load(open(os.path.join(ROOT, "config", "profile.yaml")))
SETTINGS = yaml.safe_load(open(os.path.join(ROOT, "config", "settings.yaml")))


def job(title, desc, location="Bengaluru, India", **kw):
    return {"title": title, "description": desc, "location": location, "company": "X", "url": "https://x", **kw}


def test_robotics_role_outscores_generic_it():
    r = score_job(job("Robotics Software Engineer", "ROS 2, SLAM, Nav2, Python, C++, Linux. 0-2 years of experience. MSc."), PROFILE, SETTINGS)
    w = score_job(job("Frontend Developer", "React, TypeScript, REST APIs. 2 years of experience."), PROFILE, SETTINGS)
    assert r["match_score"] >= 70
    assert w["robotics_relevance"] <= 4 and w["match_score"] < r["match_score"] - 30


def test_scores_are_not_inflated_for_thin_adverts():
    r = score_job(job("Engineer", "Join us."), PROFILE, SETTINGS)
    assert r["match_score"] < 50


def test_senior_role_is_penalised_but_not_rejected():
    r = score_job(job("Senior Robotics Engineer", "ROS 2, SLAM. 6+ years of experience."), PROFILE, SETTINGS)
    assert r["score_breakdown"]["experience"] <= 6 and r["experience_gaps"]


def test_missing_skills_are_reported():
    r = score_job(job("Robotics Engineer", "ROS 2, C++, Docker, CUDA required."), PROFILE, SETTINGS)
    assert "docker" in r["missing_skills"] and "cuda" in r["missing_skills"]
    assert "c++" in r["learning_skills"]            # learning counts as half, never as 'have'


def test_flags_and_category():
    r = score_job(job("SLAM Engineer", "ROS 2 SLAM with OpenCV computer vision on embedded boards."), PROFILE, SETTINGS)
    assert {"ROS 2", "SLAM", "Computer Vision", "Embedded"} <= set(r["flags"])
    assert r["category"] == "SLAM Engineer"


def test_required_years():
    assert required_years("You have 3+ years of experience with ROS.") == 3
    assert required_years("Experience: 2-4 years in robotics.") == 2
    assert required_years("We have been around for 20 years.") is None


def test_sponsorship_statuses_need_evidence():
    a = international.analyse
    assert a("Visa sponsorship is available.", "DE", False)["sponsorship"] == international.SPONSOR_OFFERED
    assert a("We are unable to sponsor visas.", "US", False)["sponsorship"] == international.SPONSOR_NOT
    assert a("Must have the right to work in the UK.", "GB", False)["sponsorship"] == international.SPONSOR_NOT
    assert a("Great team, free snacks.", "NL", False)["sponsorship"] == international.SPONSOR_UNCLEAR
    assert a("We do not support legacy systems.", "NL", False)["sponsorship"] == international.SPONSOR_UNCLEAR
    assert a("anything", "IN", False)["sponsorship"] == international.SPONSOR_NA
    assert a("Relocation package included.", "DE", False)["relocation"] == "Yes"
    assert a("Fluent German (C1) required.", "DE", False)["language_requirements"] == "German"


def test_language_requirement_lowers_location_score():
    base = "ROS 2 robotics engineer, Python. Visa sponsorship is available."
    en = score_job(job("Robotics Engineer", base, "Tokyo, Japan"), PROFILE, SETTINGS)
    jp = score_job(job("Robotics Engineer", base + " Business-level Japanese required.", "Tokyo, Japan"), PROFILE, SETTINGS)
    assert jp["score_breakdown"]["location"] < en["score_breakdown"]["location"]
    assert "Japanese" in jp["recommendation"]


def test_country_detection():
    assert country_from_text("Bengaluru, Karnataka") == "IN"
    assert country_from_text("Pittsburgh, PA") == "US"
    assert country_from_text("Remote") == ""
    assert country_from_text("Eindhoven") == "NL"
    assert country_from_text("Ukraine") == ""


def test_blockers_cap_the_score():
    strong = "ROS 2, SLAM, Nav2, Python, Linux, path planning, multi-robot, OpenCV. MSc robotics."
    assert score_job(job("Senior Robotics Engineer", strong), PROFILE, SETTINGS)["match_score"] <= 69
    assert score_job(job("Co-Founder & CTO Robotics", strong), PROFILE, SETTINGS)["match_score"] <= 69
    assert score_job(job("Robot Operator", strong), PROFILE, SETTINGS)["match_score"] <= 55
    us = score_job(job("Robotics Engineer", strong + " Must be authorized to work in the US.", "Boston, MA"), PROFILE, SETTINGS)
    assert us["match_score"] <= 60 and any("capped" in g for g in us["experience_gaps"])
    assert score_job(job("Robotics Engineering Technician", strong), PROFILE, SETTINGS)["match_score"] <= 55
    remote_us = score_job(job("Robotics Engineer", strong + " Remote. ITAR: must be a U.S. person.", "Chicago, IL", remote=True), PROFILE, SETTINGS)
    assert remote_us["match_score"] <= 60
