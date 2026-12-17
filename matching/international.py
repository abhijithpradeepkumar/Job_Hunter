"""Visa sponsorship, relocation, work authorisation and language checks.
Only explicit wording counts as evidence. Silence = 'unclear'."""
from __future__ import annotations

import re

SPONSOR_OFFERED = "Sponsorship explicitly offered"
SPONSOR_UNCLEAR = "Sponsorship unclear"
SPONSOR_NOT = "Not offered / authorisation required"
SPONSOR_NA = "Not needed (India)"

_NEG = [
    r"(not|unable to|cannot|can't|can not|won't|will not|do not|don't|does not|doesn't|no longer)\s+(be\s+able\s+to\s+)?"
    r"(sponsor\w*|(offer|provide|support)\s+(any\s+)?(visa|work permit|immigration|sponsorship|h-?1b))",
    r"\bno\s+(visa\s+)?sponsorship",
    r"sponsorship\s+(is\s+)?not\s+(available|offered|provided|possible)",
    r"without\s+(the\s+need\s+for\s+|requiring\s+)?(current\s+or\s+future\s+)?(visa\s+|employer\s+)?sponsorship",
    r"must\s+(already\s+)?(have|hold|possess)\s+(the\s+|a\s+|valid\s+|full\s+)*(right|authori[sz]ation|permit|eligibility)\s+to\s+work",
    r"(must|need to)\s+be\s+(legally\s+)?(authori[sz]ed|eligible)\s+to\s+work",
    r"(us|u\.s\.) (citizen|person)s?(hip)?\s+(is\s+)?required|requires?\s+(us|u\.s\.)\s+citizenship|security clearance",
    r"\bitar\b|export control.{0,40}(u\.s\.|us) person",
    r"existing\s+(right|authori[sz]ation)\s+to\s+work",
]
_POS = [
    r"visa\s+sponsorship\s+(is\s+)?(available|provided|offered|possible|supported)",
    r"(we|company)\s+(will|can|do|does)\s+(also\s+)?(offer|provide|support)?\s*(visa\s+)?sponsor",
    r"(offer|provide|support)s?\s+(full\s+)?visa\s+(sponsorship|support|assistance|processing)",
    r"sponsorship\s+(is\s+)?(available|offered|provided)",
    r"help\s+(you\s+)?(with|obtain)\s+(your\s+)?(visa|work permit|blue card)",
    r"(highly skilled migrant|kennismigrant|blue card|skilled worker visa)\s+(sponsor|support|application)",
    r"(licensed|registered|recogni[sz]ed)\s+sponsor",
    r"open to (international|global) (applicants|candidates|talent)",
]
_RELOC_POS = r"relocation\s+(support|assistance|package|bonus|allowance|budget|help)|(support|help|assist)\s+(with|your)\s+relocat|we\s+(will\s+)?(cover|pay)\s+.{0,20}relocation"
_RELOC_NEG = r"no\s+relocation|relocation\s+(is\s+)?not\s+(available|offered|provided)"
_INTL_POS = r"(international|overseas|global)\s+(applicants|candidates)\s+(are\s+)?(welcome|encouraged|considered)|apply from anywhere|open to candidates worldwide"
_LANG = {
    "German": r"(fluent|good|very good|business|native|excellent|strong)\s+(command of\s+)?german|german\s+(skills|language|is required|required|\(c1|\(b2|c1|b2)|deutsch(kenntnisse)?",
    "Dutch": r"(fluent|good|native|business)\s+dutch|dutch\s+(is required|required|language skills|speaking)",
    "Japanese": r"japanese\s+(language|fluency|proficiency|\(n[1-3]|n[1-3]|is required|required|business)|(fluent|business[- ]level|native)\s+japanese|jlpt",
    "French": r"(fluent|good|native|business)\s+french|french\s+(is required|required|language)",
    "Swedish": r"(fluent|good|native)\s+swedish|swedish\s+(is required|required)",
    "Danish": r"(fluent|good|native)\s+danish|danish\s+(is required|required)",
    "Korean": r"(fluent|native|business)\s+korean|korean\s+(is required|required)",
    "Chinese": r"(fluent|native|business)\s+(mandarin|chinese)|(mandarin|chinese)\s+(is required|required)",
}


def _any(patterns, text):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            return m.group(0)
    return None


def analyse(description: str, country: str, remote: bool) -> dict:
    text = re.sub(r"\s+", " ", description or "")
    neg = _any(_NEG, text)
    pos = _any(_POS, text)
    if country == "IN":
        status = SPONSOR_NA
    elif neg:
        status = SPONSOR_NOT          # negative evidence wins: "we cannot sponsor" contains "sponsor"
    elif pos:
        status = SPONSOR_OFFERED
    else:
        status = SPONSOR_UNCLEAR
    if re.search(_RELOC_NEG, text, re.I):
        reloc = "No"
    elif re.search(_RELOC_POS, text, re.I):
        reloc = "Yes"
    else:
        reloc = "Not stated"
    langs = [lang for lang, p in _LANG.items() if re.search(p, text, re.I)]
    intl = "Yes" if (pos or re.search(_INTL_POS, text, re.I)) else ("No" if neg else "Not stated")
    return {
        "sponsorship": status,
        "sponsorship_evidence": (neg or pos or "")[:160],
        "relocation": reloc,
        "international_applicants": intl,
        "work_authorisation_required": "Yes" if neg else "Not stated",
        "language_requirements": ", ".join(langs) if langs else "English / not stated",
        "work_mode": "Remote" if remote else ("Hybrid" if re.search(r"\bhybrid\b", text, re.I) else "Onsite"),
    }
