"""Location -> country code, region and remote detection."""
from __future__ import annotations

import re

COUNTRIES = {
    "IN": ["india", "bangalore", "bengaluru", "kochi", "cochin", "coimbatore", "chennai", "hyderabad",
           "pune", "mumbai", "delhi", "gurgaon", "gurugram", "noida", "kolkata", "ahmedabad",
           "trivandrum", "thiruvananthapuram", "kerala", "karnataka", "tamil nadu", "maharashtra",
           "telangana", "jaipur", "chandigarh", "indore", "mysore", "mysuru"],
    "NL": ["netherlands", "holland", "amsterdam", "rotterdam", "eindhoven", "delft", "utrecht",
           "the hague", "den haag", "enschede", "groningen", "nijmegen", "maassluis", "maastricht"],
    "DE": ["germany", "deutschland", "berlin", "munich", "münchen", "muenchen", "hamburg", "frankfurt",
           "stuttgart", "cologne", "köln", "dusseldorf", "düsseldorf", "karlsruhe", "dresden",
           "leipzig", "aachen", "hannover", "nuremberg", "nürnberg", "bremen", "augsburg", "wessling",
           "metzingen", "bonn", "darmstadt", "heidelberg", "mannheim", "regensburg", "ulm"],
    "GB": ["united kingdom", "uk", "england", "scotland", "wales", "london", "cambridge", "oxford",
           "birmingham", "manchester", "bristol", "edinburgh", "glasgow", "leeds", "reading",
           "milton keynes", "coventry", "sheffield", "nottingham", "newcastle", "belfast", "harwell"],
    "CH": ["switzerland", "zurich", "zürich", "geneva", "lausanne", "basel", "bern"],
    "SE": ["sweden", "stockholm", "gothenburg", "göteborg", "malmö", "malmo", "linköping", "lund"],
    "DK": ["denmark", "copenhagen", "odense", "aarhus"],
    "US": ["united states", "usa", "u.s.", "california", "massachusetts", "boston", "san francisco",
           "mountain view", "palo alto", "pittsburgh", "seattle", "austin", "new york", "texas",
           "san jose", "los angeles", "denver", "colorado", "michigan", "detroit", "foster city",
           "sunnyvale", "redwood city", "san diego", "atlanta", "chicago", "ohio", "arizona",
           "washington", "virginia", "oregon", "utah", "georgia", "florida", "nevada", "salt lake"],
    "CA": ["canada", "toronto", "montreal", "montréal", "vancouver", "waterloo", "ottawa",
           "calgary", "edmonton", "ontario", "quebec", "british columbia"],
    "SG": ["singapore"],
    "JP": ["japan", "tokyo", "osaka", "kyoto", "yokohama", "nagoya", "fukuoka"],
    "AU": ["australia", "sydney", "melbourne", "brisbane", "perth", "adelaide", "canberra"],
    "AE": ["united arab emirates", "uae", "dubai", "abu dhabi"],
    "IE": ["ireland", "dublin", "cork", "galway"],
    "FR": ["france", "paris", "lyon", "toulouse", "grenoble"],
    "ES": ["spain", "madrid", "barcelona"],
    "IT": ["italy", "milan", "milano", "turin", "torino", "genoa", "genova", "rome"],
    "AT": ["austria", "vienna", "wien", "graz", "linz"],
    "BE": ["belgium", "brussels", "leuven", "ghent"],
    "NO": ["norway", "oslo", "trondheim"],
    "FI": ["finland", "helsinki", "tampere"],
    "PL": ["poland", "warsaw", "krakow", "kraków", "wroclaw"],
    "CZ": ["czech", "prague", "brno"],
    "PT": ["portugal", "lisbon", "porto"],
    "KR": ["korea", "seoul"],
    "CN": ["china", "shanghai", "beijing", "shenzhen"],
    "IL": ["israel", "tel aviv"],
    "NZ": ["new zealand", "auckland"],
}
COUNTRY_NAMES = {
    "IN": "India", "NL": "Netherlands", "DE": "Germany", "GB": "United Kingdom", "CH": "Switzerland",
    "SE": "Sweden", "DK": "Denmark", "US": "United States", "CA": "Canada", "SG": "Singapore",
    "JP": "Japan", "AU": "Australia", "AE": "UAE", "IE": "Ireland", "FR": "France", "ES": "Spain",
    "IT": "Italy", "AT": "Austria", "BE": "Belgium", "NO": "Norway", "FI": "Finland", "PL": "Poland",
    "CZ": "Czechia", "PT": "Portugal", "KR": "South Korea", "CN": "China", "IL": "Israel",
    "NZ": "New Zealand",
}
# US state abbreviations at the end of "City, ST"
_US_STATE = re.compile(r",\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b")
_PATTERNS = {code: re.compile(r"(?<![a-z])(" + "|".join(re.escape(w) for w in words) + r")(?![a-z])")
             for code, words in COUNTRIES.items()}
REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere|distributed|telecommute)\b", re.I)


def country_from_text(text: str) -> str:
    """Best-guess ISO-2 code for a location string ('' if unknown)."""
    if not text:
        return ""
    if _US_STATE.search(text):
        return "US"
    low = text.lower()
    best, pos = "", 10**9
    for code, pat in _PATTERNS.items():
        m = pat.search(low)
        if m and m.start() < pos:          # first-mentioned place wins
            best, pos = code, m.start()
    return best


def country_name(code: str) -> str:
    return COUNTRY_NAMES.get(code, code or "Unknown")


def is_remote(location: str, description: str = "", flag: bool | None = None) -> bool:
    if flag is True:
        return True
    if REMOTE_RE.search(location or ""):
        return True
    return bool(re.search(r"\b(fully remote|100% remote|remote[- ]first|remote position)\b", description or "", re.I))
