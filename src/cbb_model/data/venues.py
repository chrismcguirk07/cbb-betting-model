"""NCAA Men's Basketball venue elevation, conference tier, and team normalization metadata."""

from __future__ import annotations

import re

# High-altitude NCAA D1 home cities / states (elevation >= 4,000 ft) where visiting teams
# experience measurable aerobic fatigue & shooting / pace shifts (especially vs sea-level teams).
HIGH_ALTITUDE_CITIES: dict[tuple[str, str], float] = {
    ("laramie", "wy"): 7220.0,
    ("usaf academy", "co"): 7000.0,
    ("air force academy", "co"): 7000.0,
    ("colorado springs", "co"): 6500.0,
    ("flagstaff", "az"): 6910.0,
    ("cedar city", "ut"): 5846.0,
    ("boulder", "co"): 5430.0,
    ("albuquerque", "nm"): 5312.0,
    ("denver", "co"): 5280.0,
    ("fort collins", "co"): 5003.0,
    ("bozeman", "mt"): 4820.0,
    ("greeley", "co"): 4675.0,
    ("salt lake city", "ut"): 4650.0,
    ("logan", "ut"): 4534.0,
    ("provo", "ut"): 4551.0,
    ("orem", "ut"): 4774.0,
    ("ogden", "ut"): 4300.0,
    ("pocatello", "id"): 4462.0,
    ("reno", "nv"): 4505.0,
    ("el paso", "tx"): 3900.0,
    ("las cruces", "nm"): 3900.0,
    ("missoula", "mt"): 3209.0,
    ("lubbock", "tx"): 3202.0,
    ("boise", "id"): 2730.0,
}

# ESPN conference group IDs for Power / High-Major conferences (used for tiering & audit splits)
HIGH_MAJOR_CONF_IDS: set[int] = {
    2,   # ACC
    4,   # Big East
    7,   # Big Ten
    8,   # Big 12
    21,  # Pac-12 (historical 2021-2024)
    23,  # SEC
}

UPPER_MID_MAJOR_CONF_IDS: set[int] = {
    3,   # Atlantic 10
    29,  # West Coast (Gonzaga, Saint Mary's)
    44,  # Mountain West
    62,  # American Athletic
    18,  # Missouri Valley
}

# Common canonical aliases for cross-source matching (ESPN <-> Kalshi <-> Novig)
TEAM_NAME_ALIASES: dict[str, str] = {
    "uconn": "connecticut",
    "uconn huskies": "connecticut",
    "connecticut huskies": "connecticut",
    "unc": "north carolina",
    "north carolina tar heels": "north carolina",
    "nc state": "north carolina state",
    "nc state wolfpack": "north carolina state",
    "ole miss": "mississippi",
    "ole miss rebels": "mississippi",
    "miss st": "mississippi state",
    "mississippi st": "mississippi state",
    "pitt": "pittsburgh",
    "pitt panthers": "pittsburgh",
    "usc": "southern california",
    "usc trojans": "southern california",
    "ucf": "central florida",
    "ucf knights": "central florida",
    "smu": "southern methodist",
    "tcu": "texas christian",
    "byu": "brigham young",
    "lsu": "louisiana state",
    "vcu": "virginia commonwealth",
    "unlv": "nevada las vegas",
    "utep": "texas el paso",
    "utsa": "texas san antonio",
    "uab": "alabama birmingham",
    "umbc": "maryland baltimore county",
    "umass": "massachusetts",
    "umkc": "kansas city",
    "fau": "florida atlantic",
    "fiu": "florida international",
    "miami fl": "miami",
    "miami hurricanes": "miami",
    "miami oh": "miami ohio",
    "miami redhawks": "miami ohio",
    "st johns": "saint johns",
    "st marys": "saint marys",
    "st bonaventure": "saint bonaventure",
    "st josephs": "saint josephs",
    "st peters": "saint peters",
    "st thomas": "saint thomas",
    "st louis": "saint louis",
    "loyola chi": "loyola chicago",
    "loyola md": "loyola maryland",
    "cal": "california",
    "cal baptist": "california baptist",
    "csun": "cal state northridge",
    "csuf": "cal state fullerton",
    "csub": "cal state bakersfield",
    "ucsb": "uc santa barbara",
    "ucsd": "uc san diego",
    "uci": "uc irvine",
    "ucr": "uc riverside",
    "ucd": "uc davis",
    "ualbany": "albany",
    "university at albany": "albany",
    "siue": "siu edwardsville",
    "liu": "long island",
    "njit": "new jersey tech",
    "fdu": "fairleigh dickinson",
    "app st": "appalachian state",
    "app state": "appalachian state",
    "sam houston": "sam houston state",
    "etbu": "east texas baptist",
    "etamu": "east texas a m",
    "texas am": "texas a m",
    "texas a&m": "texas a m",
    "florida am": "florida a m",
    "alabama am": "alabama a m",
    "prairie view": "prairie view a m",
    "grambling": "grambling state",
    "mcneese": "mcneese state",
    "nicholls": "nicholls state",
    "stephen f austin": "sfa",
    "sfa lumberjacks": "sfa",
    "little rock": "arkansas little rock",
    "ul monroe": "louisiana monroe",
    "ulm": "louisiana monroe",
    "louisiana": "louisiana lafayette",
    "ut arlington": "texas arlington",
    "ut martin": "tennessee martin",
    "utrgv": "texas rio grande valley",
    "south carolina upstate": "usc upstate",
    "penn": "pennsylvania",
    "upenn": "pennsylvania",
    "iu indy": "iupui",
    "purdue fort wayne": "fort wayne",
    "charleston": "college of charleston",
    "omaha": "nebraska omaha",
    "seattle u": "seattle",
    "queens": "queens nc",
    "queens university": "queens nc",
    "west georgia": "west georgia",
    "mercyhurst": "mercyhurst",
    "le moyne": "le moyne",
    "stonehill": "stonehill",
    "lindenwood": "lindenwood",
    "southern indiana": "southern indiana",
    "east tennessee state": "etsu",
    "middle tennessee": "middle tennessee state",
    "western kentucky": "wku",
    "florida gulf coast": "fgcu",
    "north carolina a t": "nc a t",
    "north carolina central": "nc central",
    "unc wilmington": "uncw",
    "unc greensboro": "uncg",
    "unc asheville": "unca",
    "boston u": "boston university",
    "george washington": "gw",
    "saint francis pa": "saint francis",
    "st francis": "saint francis",
    "central connecticut": "central connecticut state",
    "ccsu": "central connecticut state",
    "se louisiana": "southeastern louisiana",
    "nw state": "northwestern state",
    "se missouri state": "southeast missouri state",
    "semo": "southeast missouri state",
    "n kentucky": "northern kentucky",
    "e kentucky": "eastern kentucky",
    "w carolina": "western carolina",
    "e carolina": "east carolina",
    "s carolina": "south carolina",
    "n carolina": "north carolina",
    "s dakota": "south dakota",
    "n dakota": "north dakota",
    "s dakota st": "south dakota state",
    "n dakota st": "north dakota state",
    "s dakota state": "south dakota state",
    "n dakota state": "north dakota state",
    "miss st": "mississippi state",
    "miss state": "mississippi state",
    "penn st": "penn state",
    "penn state": "penn state",
    "lsu tigers": "louisiana state",
    "louisiana state": "louisiana state",
    "cal poly": "cal poly",
    "cal state northridge": "cal state northridge",
    "cal state fullerton": "cal state fullerton",
    "cal state bakersfield": "cal state bakersfield",
    "charleston southern": "charleston southern",
    "usc upstate": "usc upstate",
    "s illinois": "southern illinois",
    "n illinois": "northern illinois",
    "e illinois": "eastern illinois",
    "w illinois": "western illinois",
    "c michigan": "central michigan",
    "e michigan": "eastern michigan",
    "w michigan": "western michigan",
    "e washington": "eastern washington",
    "c arkansas": "central arkansas",
    "s utah": "southern utah",
    "s alabama": "south alabama",
    "s florida": "south florida",
    "n colorado": "northern colorado",
    "n arizona": "northern arizona",
    "n iowa": "northern iowa",
    "s miss": "southern miss",
    "va tech": "virginia tech",
    "ga tech": "georgia tech",
    "la tech": "louisiana tech",
}

_PROTECTED_SCHOOL_TOKENS = frozenset({
    "state", "st", "tech", "poly", "southern", "northern", "eastern", "western",
    "central", "monroe", "upstate", "atlantic", "international", "city", "valley",
    "christian", "coastal", "pacific", "am", "a", "m", "bakersfield", "fullerton",
    "northridge", "lafayette", "baptist", "edwardsville", "chicago", "maryland",
    "il", "oh", "fl", "pa", "nc", "sc", "college", "university", "univ",
    "san", "santa", "diego", "barbara", "irvine", "riverside", "davis",
})


def venue_elevation_ft(city: str | None, state: str | None) -> float:
    """Return approximate venue elevation in feet (0.0 for non-altitude venues)."""
    c = str(city or "").strip().lower()
    s = str(state or "").strip().lower()
    if not c or not s:
        return 0.0
    return float(HIGH_ALTITUDE_CITIES.get((c, s), 0.0))


def conference_tier(conf_id: int | float | None) -> int:
    """Map ESPN conference ID -> 1 (High-Major), 2 (Upper Mid-Major), 3 (Mid/Low-Major)."""
    if conf_id is None:
        return 3
    try:
        cid = int(conf_id)
    except Exception:
        return 3
    if cid in HIGH_MAJOR_CONF_IDS:
        return 1
    if cid in UPPER_MID_MAJOR_CONF_IDS:
        return 2
    return 3


def normalize_cbb_team_key(name: str) -> str:
    """Normalize NCAA Men's D1 team names for reliable cross-source matching."""
    raw = str(name or "").strip().lower()
    # Direct lookup before punctuation/st normalization handles keys like "texas a&m" / "s dakota st"
    raw_clean = re.sub(r"[.'()\-]+", " ", raw)
    raw_clean = re.sub(r"\s+", " ", raw_clean).strip()
    if raw_clean in TEAM_NAME_ALIASES:
        return TEAM_NAME_ALIASES[raw_clean]
    s = raw.replace("&", " ").replace("'", "").replace(".", " ").replace("-", " ").replace("(", " ").replace(")", " ")
    s = re.sub(r"\bst\b", "state", s)
    # Restore "saint" when "st" was at the start (e.g. "st johns" -> "saint johns")
    s = re.sub(r"^state\s+", "saint ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s in TEAM_NAME_ALIASES:
        return TEAM_NAME_ALIASES[s]
    # Also try stripping trailing mascot tokens only if none are distinguishing school tokens
    parts = s.split()
    if len(parts) >= 2:
        for cut in (1, 2):
            if len(parts) > cut:
                stripped = parts[:-cut]
                suffix = parts[-cut:]
                if any(tok in _PROTECTED_SCHOOL_TOKENS for tok in suffix):
                    continue
                prefix = " ".join(stripped)
                if prefix in TEAM_NAME_ALIASES:
                    return TEAM_NAME_ALIASES[prefix]
    return s
