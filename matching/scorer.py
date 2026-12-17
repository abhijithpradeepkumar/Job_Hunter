"""Rule-based match scoring (no paid AI calls).

Weights (out of 100): robotics relevance 30, technical skills 25,
experience 15, education 10, location 10, role quality 10.
Each part explains itself so the score can be checked by hand."""
from __future__ import annotations

import re

from . import international
from .geo import country_from_text, country_name, is_remote
from .keywords import (GENERIC_IT_TITLE, JUNIOR_TITLE, NON_ENGINEERING_TITLE, ROBOTICS_BODY, ROBOTICS_TITLE, SENIOR_TITLE,
                       classify_category, find_skills, flags_for)

_YEARS = re.compile(r"(?:(?:at least|minimum(?: of)?|min\.?)\s*)?(\d{1,2})\s*(?:\+|-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?)", re.I)

# Interview topics and preparation advice per skill.
PREP = {
    "c++": "Modern C++ (17/20): RAII, smart pointers, templates, move semantics; build a small ROS 2 C++ node and publish it on GitHub.",
    "ros 2": "ROS 2 nodes, topics/services/actions, QoS, launch files, lifecycle nodes, tf2.",
    "ros": "ROS 1 vs ROS 2 differences, tf, message types, rosbag.",
    "nav2": "Nav2 behaviour trees, costmaps, planners/controllers, AMCL; tune it on your RPLIDAR robot.",
    "slam": "Graph-based vs filter-based SLAM, loop closure, slam_toolbox / Cartographer parameters.",
    "localization": "AMCL, EKF localisation (robot_localization), odometry drift.",
    "motion planning": "A*, RRT/RRT*, OMPL, trajectory optimisation, collision checking.",
    "path planning": "A*, D* Lite, CBS and prioritised planning trade-offs (your MSc project).",
    "multi-robot": "Conflict-Based Search, deadlocks, fleet traffic management.",
    "sensor fusion": "Kalman filter / EKF derivation, IMU + wheel odometry + LiDAR fusion.",
    "control systems": "PID tuning, MPC basics, stability, discrete-time control.",
    "kinematics": "Forward / inverse kinematics, DH parameters, Jacobians (use your 5-DOF arm).",
    "computer vision": "Camera calibration, feature matching, epipolar geometry, OpenCV pipelines.",
    "object detection": "YOLO-family detectors, segmentation, evaluation metrics (mAP, IoU).",
    "deep learning": "CNNs, training loops, overfitting, deployment on edge devices.",
    "pytorch": "PyTorch tensors, autograd, a small training script.",
    "embedded systems": "Interrupts, memory-mapped I/O, timers, low-power design.",
    "firmware": "Bootloaders, state machines, debugging with JTAG/SWD.",
    "rtos": "FreeRTOS tasks, queues, semaphores, priority inversion.",
    "microcontrollers": "STM32 HAL vs bare-metal registers, peripherals, DMA.",
    "can bus": "CAN frames, arbitration, CANopen basics.",
    "linux": "Linux processes, systemd, shell scripting, cross-compiling.",
    "docker": "Dockerfiles for ROS 2 workspaces, multi-stage builds.",
    "gazebo": "Gazebo / Isaac Sim world files, sensor plugins, sim-to-real gap.",
    "px4": "PX4 architecture, uORB, offboard control via MAVROS / micro-ROS.",
    "ardupilot": "ArduPilot modes, MAVLink messages, SITL testing.",
    "python": "Python data structures, OOP, testing with pytest, asyncio basics.",
    "machine learning": "Bias/variance, evaluation, feature engineering.",
    "reinforcement learning": "SARSA vs Q-learning, policy gradients (your hotel robot project).",
    "lidar": "LiDAR point clouds, scan matching (ICP), PCL basics.",
    "manipulation": "Grasp planning, MoveIt pipelines, pick-and-place.",
    "matlab": "MATLAB/Simulink control models.",
    "cuda": "GPU basics, TensorRT inference on Jetson.",
}


def profile_skillset(profile: dict) -> tuple[set[str], set[str]]:
    have: set[str] = set()
    for group in (profile.get("skills") or {}).values():
        have.update(s.lower() for s in group)
    for exp in profile.get("experience") or []:
        have.update(s.lower() for s in exp.get("skills") or [])
    learning = {s.lower() for s in profile.get("learning") or []}
    return have, learning


def required_years(text: str) -> int | None:
    found = []
    for sentence in re.split(r"(?<=[.;\n•])", text or ""):
        if not re.search(r"experience|expérience|erfahrung", sentence, re.I):
            continue
        for m in _YEARS.finditer(sentence):
            lo = int(m.group(1))
            if 0 < lo <= 20:
                found.append(lo)
    if not found:
        return None
    found.sort()
    return found[len(found) // 2]           # median: one "10+ years C" line shouldn't dominate


def score_job(job: dict, profile: dict, settings: dict) -> dict:
    title = job.get("title", "")
    desc = job.get("description", "")
    text = f"{title}\n{desc}"
    loc_cfg = settings.get("locations", {})

    # ---- location / country
    country = job.get("country_hint") or country_from_text(job.get("location", ""))
    if not country and job.get("source") == "Arbeitnow":
        country = "DE"
    remote = is_remote(job.get("location", ""), desc, job.get("remote"))
    intl = international.analyse(desc, country, remote)

    # ---- 1. robotics relevance (30)
    title_hit = bool(ROBOTICS_TITLE.search(title))
    body_hits = len(ROBOTICS_BODY.findall(desc))
    generic = bool(GENERIC_IT_TITLE.search(title)) and not title_hit
    robotics = (18 if title_hit else 0) + min(12, body_hits * 1.5)
    if generic:
        robotics = min(robotics, 4)
    robotics = round(min(30, robotics), 1)

    # ---- 2. technical skills (25)
    have, learning = profile_skillset(profile)
    required = find_skills(text)
    matched = [s for s in required if s in have]
    partial = [s for s in required if s in learning and s not in have]
    missing = [s for s in required if s not in have and s not in learning]
    if required:
        ratio = (len(matched) + 0.5 * len(partial)) / max(len(required), 4)
        skills_score = round(25 * min(1.0, ratio), 1)
    else:
        skills_score = 8.0                      # nothing to compare against: stay neutral-low

    # ---- 3. experience (15)
    years = required_years(desc)
    senior = bool(SENIOR_TITLE.search(title))
    junior = bool(JUNIOR_TITLE.search(title))
    if junior:
        exp_score = 15
    elif years is None:
        exp_score = 8 if senior else 12
    else:
        exp_score = {0: 15, 1: 15, 2: 15, 3: 14, 4: 11, 5: 8, 6: 5, 7: 4}.get(years, 2)
    if senior and not junior:
        exp_score = min(exp_score, 6)
    exp_gap = []
    if years and years > 3:
        exp_gap.append(f"Asks for about {years}+ years; you'd be on the low side, so lead with your robotics projects.")
    if senior and not junior:
        exp_gap.append("Senior-level title: likely a stretch for 0-3 years of robotics experience.")

    # ---- 4. education (10)
    if re.search(r"ph\.?d\.?\s*(is\s+)?(required|mandatory)|must have a ph\.?d", desc, re.I):
        edu, edu_note = 3, "PhD required."
    elif re.search(r"ph\.?d", desc, re.I) and not re.search(r"master|msc|m\.sc|ms degree", desc, re.I):
        edu, edu_note = 6, "PhD mentioned; MSc may be accepted."
    elif re.search(r"master|msc|m\.sc|\bms\b|graduate degree", desc, re.I):
        edu, edu_note = 10, "MSc requested; you have MSc Robotics."
    elif re.search(r"bachelor|b\.?tech|b\.?e\.|bsc|degree in", desc, re.I):
        edu, edu_note = 9, "Bachelor's requested; you exceed it."
    else:
        edu, edu_note = 8, "No degree requirement stated."
    if re.search(r"robotics|mechatronic|electronic|electrical|computer science|engineering", desc, re.I):
        edu = min(10, edu + 1) if edu >= 6 else edu

    # ---- 5. location / relocation (10)
    if country == "IN":
        city_hit = any(c in job.get("location", "").lower() for c in loc_cfg.get("india_preferred", []))
        loc = 10 if city_hit else 9
    elif remote and not country:
        loc = loc_cfg.get("remote_score", 8)
    else:
        loc = loc_cfg.get("country_scores", {}).get(country, loc_cfg.get("default_country_score", 4))
        if remote:
            loc = max(loc, loc_cfg.get("remote_score", 8) - 1)
    if country != "IN":
        if intl["sponsorship"] == international.SPONSOR_OFFERED:
            loc = min(10, loc + 2)
        elif intl["sponsorship"] == international.SPONSOR_NOT and not remote:
            loc = min(loc, 2)
        if intl["relocation"] == "Yes":
            loc = min(10, loc + 1)
        if intl["language_requirements"] != "English / not stated":
            loc = min(loc, 2)
            exp_gap.append(f"Requires {intl['language_requirements']} language skills.")

    # ---- 6. role quality / growth (10)
    quality = 5
    if title_hit:
        quality += 2
    if re.search(r"mentor|training|learning budget|career (growth|development)|graduate program", desc, re.I):
        quality += 1
    if job.get("salary"):
        quality += 1
    if re.search(r"contract|temporary|freelance|part[- ]time", f"{job.get('employment_type', '')} {title}", re.I):
        quality -= 2
    if len(desc) < 400:
        quality -= 1                            # thin advert: harder to judge
    quality = max(0, min(10, quality))

    total = round(robotics + skills_score + exp_score + edu + loc + quality)
    total = max(0, min(100, total))
    # Hard caps: a strong skills overlap must not hide a blocker.
    caps = []
    if senior and not junior:
        caps.append((69, "Senior / leadership title"))
    if NON_ENGINEERING_TITLE.search(title) and not re.search(r"\bengineer\b|\bdeveloper\b", title, re.I):
        caps.append((55, "Not an engineering role"))
    if country not in ("IN", "") and intl["sponsorship"] == international.SPONSOR_NOT:
        caps.append((60, "Existing work authorisation required"))
    if country != "IN" and intl["language_requirements"] != "English / not stated":
        caps.append((65, f"{intl['language_requirements']} required"))
    for cap, reason in caps:
        if total > cap:
            total = cap
            exp_gap.append(f"Score capped at {cap}: {reason.lower()}.")

    # ---- explanation
    why = []
    if title_hit:
        why.append("Robotics-focused role.")
    if matched:
        why.append("Matches your skills: " + ", ".join(matched[:10]) + ".")
    for proj in profile.get("projects") or []:
        if set(t.lower() for t in proj.get("tags", [])) & set(required + [title.lower()]):
            why.append(f"Relevant project: {proj['name']}.")
            break
    if junior:
        why.append("Junior / graduate level.")
    if intl["sponsorship"] == international.SPONSOR_OFFERED:
        why.append("Visa sponsorship is stated in the advert.")
    if not why:
        why.append("Weak overlap with your profile.")

    if total >= 80:
        rec = "Strongly apply"
    elif total >= 65:
        rec = "Apply"
    elif total >= 50:
        rec = "Consider (stretch)"
    else:
        rec = "Skip"
    if country not in ("IN", "") and intl["sponsorship"] == international.SPONSOR_NOT and rec != "Skip":
        rec += " - only if you already have work authorisation"
    if intl["language_requirements"] != "English / not stated" and country != "IN" and rec != "Skip":
        rec += f" - needs {intl['language_requirements']}"

    prep = [PREP[s] for s in missing + partial if s in PREP][:6]
    if not prep and required:
        prep = [PREP[s] for s in matched if s in PREP][:3]

    return {
        "match_score": total,
        "score_breakdown": {"robotics": robotics, "skills": skills_score, "experience": exp_score,
                            "education": edu, "location": loc, "quality": quality},
        "robotics_relevance": robotics,
        "country_code": country,
        "country": country_name(country) if country else ("Remote" if remote else "Unknown"),
        "region": "India" if country == "IN" else ("Remote" if remote and not country else "International"),
        "remote": remote,
        "category": classify_category(title, desc),
        "flags": flags_for(text),
        "required_skills": required,
        "matched_skills": matched,
        "learning_skills": partial,
        "missing_skills": missing,
        "experience_required": f"{years}+ years" if years else ("Entry level" if junior else "Not stated"),
        "experience_gaps": exp_gap,
        "education_note": edu_note,
        "why_match": why,
        "preparation": prep,
        "recommendation": rec,
        **intl,
    }
