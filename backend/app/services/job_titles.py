"""Read job titles the way employers write them.

"RN", "Registered Nurses" and "Nurse - Registered" are one job. A search and an advertised title
both go through the same steps here, so they meet even when neither side used the other's words.
"""
from __future__ import annotations

import html
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property, lru_cache

from app.job_locations import place_key

WORD = re.compile(r"[^\W_]+(?:\+\+|#)?")

# How a word is separated from the one before it. "Civil & Structural Engineer" joins two kinds of
# engineer, while "Chef - Assistant Manager" starts a new thought.
NEXT, JOINED, BREAK = 0, 1, 2
BREAKS = re.compile(r"[,()\[\]{}:;|•·–—]|\s[-‐‑]|[-‐‑]\s")

# Words that end in "s" without being plurals, or whose plural means something else.
# An accounts manager works in finance and an account manager works in sales.
KEEP_S = {"news", "series", "always", "customs", "accounts", "species", "securities"}
PLURALS = {
    "mechanics": "mechanic", "paramedics": "paramedic", "medics": "medic", "clinics": "clinic",
    "academics": "academic", "graphics": "graphic", "buses": "bus", "wives": "wife", "midwives": "midwife",
    "housewives": "housewife", "maths": "mathematics", "math": "mathematics", "rns": "rn", "ains": "ain",
    "gyms": "gym", "vets": "vet", "eas": "ea",
}

# One word that stands for another. Plurals have already been removed.
WORDS = {
    # Spelling
    "laborer": "labourer", "labor": "labour", "counselor": "counsellor", "counseling": "counselling",
    "pediatric": "paediatric", "pediatrics": "paediatrics", "pediatrician": "paediatrician",
    "orthopedic": "orthopaedic", "anesthetic": "anaesthetic", "anesthetist": "anaesthetist",
    "anesthesia": "anaesthesia", "hematology": "haematology", "center": "centre", "programme": "program",
    "organization": "organisation", "organizational": "organisational", "sterilization": "sterilisation",
    "sterilizing": "sterilising", "adviser": "advisor", "dietician": "dietitian", "jeweler": "jeweller",
    "licence": "license", "defense": "defence", "molder": "moulder",
    # Titles that name a gender
    "waitress": "waiter", "waitstaff": "waiter", "barman": "bartender", "barmaid": "bartender",
    "barstaff": "bartender", "storeman": "storeperson", "storewoman": "storeperson", "salesman": "salesperson",
    "saleswoman": "salesperson", "tradesman": "tradesperson", "tradie": "tradesperson", "foreman": "foreperson",
    "handyman": "handyperson", "groundsman": "groundsperson", "wardsman": "wardsperson", "linesman": "lineworker",
    "lineman": "lineworker", "fireman": "firefighter", "stockman": "stockperson", "dogman": "dogger",
    "draftsman": "drafter", "draughtsman": "drafter", "draftsperson": "drafter", "draughtsperson": "drafter",
    # Short forms
    "rn": "registered nurse", "een": "enrolled nurse", "ain": "assistant nursing", "pca": "personal care assistant",
    "pcw": "personal care worker", "gp": "general practitioner", "rmo": "resident medical officer",
    "hmo": "hospital medical officer", "jmo": "junior medical officer", "physio": "physiotherapist",
    "ect": "early childhood teacher", "ece": "early childhood educator", "slso": "school learning support officer",
    "oshc": "outside school hour care", "oosh": "outside school hour care", "bdm": "business development manager",
    "bde": "business development executive", "admin": "administration", "administrative": "administration",
    "rep": "representative", "lab": "laboratory", "asst": "assistant", "mgr": "manager", "coord": "coordinator",
    "exec": "executive", "snr": "senior", "sr": "senior", "jnr": "junior", "jr": "junior", "uni": "university",
    "comm": "communication", "ops": "operation", "qa": "quality assurance", "qc": "quality control",
    "ict": "it", "grad": "graduate", "engineering": "engineer", "engr": "engineer", "swe": "software engineer",
    "sde": "software engineer", "sre": "site reliability engineer", "telco": "telecommunication",
    "sparky": "electrician", "chippy": "carpenter", "brickie": "bricklayer",
    "servicedesk": "helpdesk", "callcentre": "contactcentre",
    **dict.fromkeys(("ohs", "hse", "ehs", "hseq", "sheq", "hsse", "ohse"), "whs"),
}

# Several words that stand for one idea. The longest match wins.
PHRASES = {
    # One word or two
    "boiler maker": "boilermaker", "kitchen hand": "kitchenhand", "farm hand": "farmhand", "wait staff": "waiter",
    "wait person": "waiter", "bar staff": "bartender", "bar person": "bartender", "bar tender": "bartender",
    "child care": "childcare", "health care": "healthcare", "book keeper": "bookkeeper", "store person": "storeperson",
    "store man": "storeperson", "fire fighter": "firefighter", "hair dresser": "hairdresser",
    "hair stylist": "hairstylist", "hair styling": "hairdressing", "cabinet maker": "cabinetmaker",
    "panel beater": "panelbeater", "fork lift": "forklift", "sheet metal": "sheetmetal", "line worker": "lineworker",
    "house keeper": "housekeeper", "house keeping": "housekeeping", "trade person": "tradesperson",
    "sale person": "salesperson", "salespeople": "salesperson", "sale people": "salesperson",
    "handy person": "handyperson", "handy man": "handyperson", "ward person": "wardsperson",
    "ground person": "groundsperson", "co ordinator": "coordinator", "co ordination": "coordination",
    "web site": "website", "data base": "database", "dev op": "devop", "dev ops": "devop", "night fill": "nightfill",
    "night filler": "nightfiller", "drain layer": "drainlayer", "caseworker": "case worker",
    "block layer": "bricklayer", "blocklayer": "bricklayer",
    "work shop": "workshop", "fit out": "fitout", "shop fitter": "shopfitter", "gas fitter": "gasfitter",
    # Same idea, different words
    "data centre": "datacentre", "call centre": "contactcentre", "contact centre": "contactcentre",
    "help desk": "helpdesk", "service desk": "helpdesk", "f b": "food beverage", "fnb": "food beverage",
    "p c": "people culture", "pick packer": "pickpacker", "picker packer": "pickpacker",
    "pick pack": "pickpacker", "picking packing": "pickpacker", "cyber security": "cybersecurity",
    "out school hour care": "outside school hour care",
    "before after school care": "outside school hour care",
    **dict.fromkeys((
        "health safety", "work health safety", "workplace health safety", "occupational health safety",
        "health safety environment", "work health safety environment", "health safety environment quality",
        "safety health environment", "quality health safety", "environment health safety",
        "environmental health safety", "whs environment", "whs quality"), "whs"),
    # Truck licences come before the usual meaning of HR
    "hr driver": "heavy rigid driver", "hr truck": "heavy rigid truck", "hr license": "heavy rigid license",
    "hr class": "heavy rigid class", "hc driver": "heavy combination driver", "hc truck": "heavy combination truck",
    "mc driver": "multi combination driver", "mc truck": "multi combination truck",
    "mr driver": "medium rigid driver", "mr truck": "medium rigid truck", "lr driver": "light rigid driver",
    "hr mc driver": "heavy rigid driver", "hr hc driver": "heavy rigid driver", "hc mc driver": "heavy combination driver",
    "mr hr driver": "heavy rigid driver", "hd fitter": "heavy diesel fitter", "hd mechanic": "heavy diesel mechanic",
    "hv mechanic": "heavy vehicle mechanic", "lv mechanic": "light vehicle mechanic",
    "line haul": "linehaul", "hr": "human resource",
    # VET is also vocational education and training, and OT is also operational technology
    "vet nurse": "veterinary nurse", "vet nursing": "veterinary nursing", "vet receptionist": "veterinary receptionist",
    "vet assistant": "veterinary assistant", "vet clinic": "veterinary clinic", "vet hospital": "veterinary hospital",
    "vet practice": "veterinary practice", "vet trainer": "vocational trainer", "vet teacher": "vocational teacher",
    "vet coordinator": "vocational coordinator", "vet assessor": "vocational assessor", "vet school": "vocational school",
    "vet student": "vocational student", "vet delivery": "vocational delivery", "vet": "veterinarian",
    "ea to": "executive assistant to", "pa to": "personal assistant to", "ea pa": "executive assistant personal assistant",
    "pa ea": "personal assistant executive assistant", "executive assistant ea": "executive assistant",
    "registered nurse rn": "registered nurse", "enrolled nurse en": "enrolled nurse",
    **{f"ot {word}": f"operationaltechnology {word}" for word in (
        "security", "cyber", "cybersecurity", "network", "engineer", "system", "infrastructure", "analyst", "architect",
        "support", "it", "administrator", "technology")},
    "it ot": "it operationaltechnology", "ot available": "overtime available", "ot": "occupational therapist",
    **{f"{word} tech": f"{word} technician" for word in (
        "laboratory", "field", "service", "pharmacy", "dental", "hvac", "support", "maintenance", "network",
        "desktop", "sterilisation", "theatre", "surgical", "anaesthetic", "nail", "lash", "auto", "automotive",
        "electrical", "mechanical", "veterinary", "refrigeration", "it", "workshop", "bike")},
    # Technology
    "artificial intelligence": "ai", "machine learning": "ml", "deep learning": "ml", "reinforcement learning": "ml",
    "front end": "frontend", "back end": "backend",
    "full stack": "fullstack", "ai developer": "ai engineer", "ai ml engineer": "ai engineer ml engineer",
    "ml ai engineer": "ai engineer ml engineer", "software developer engineer": "software engineer",
    "software development engineer": "software engineer", "software developer": "software engineer",
    "software development": "software engineer", "engineer software": "software engineer",
    "business dev": "business development", "dev": "developer",
    **{f"{word} development": f"{word} developer" for word in (
        "web", "application", "app", "mobile", "game", "frontend", "backend", "fullstack", "java", "python", "net",
        "ios", "android", "salesforce", "website", "database", "sql", "javascript", "cloud", "api", "ui")},
    # Terms and levels
    "entry level": "entrylevel", "new graduate": "graduate", "full time": "fulltime", "part time": "parttime",
    "fixed term": "fixedterm", "max term": "fixedterm", "cyber": "cybersecurity",
}
JOINING = {"and", "or", "und", "et"}
LINKING = {"of", "in", "for", "with", "at"}
ARTICLES = {"the", "a", "an"}

# Words about the level or the contract. "Software (New Grad) Engineer" is still a software engineer.
TERMS = {
    "graduate", "entrylevel", "junior", "senior", "casual", "permanent", "temporary", "fulltime", "parttime",
    "contract", "fixedterm", "relief", "experienced", "intermediate", "multiple", "various",
}
# Words that may come before a job without changing which job it is: "Project Engineer - Mechanical".
GENERAL = TERMS | {
    "registered", "enrolled", "clinical", "qualified", "licensed", "certified", "project", "site", "design", "field",
    "service", "maintenance", "facility", "critical", "support", "building", "classroom", "school", "general",
    "associate", "assistant", "lead", "principal", "staff", "head", "chief", "trainee", "apprentice", "cadet",
    "deputy", "acting", "locum", "agency", "night", "day", "weekend", "group", "regional", "national", "local",
}
# "Analyst - Business Bank" is not a business analyst, but "Engineer - Civil Infrastructure" is a civil engineer.
COMMON = {"business", "project", "data", "product", "sale", "service", "customer", "account", "property", "office"}
# "Project Finance Manager" is not a project manager, so these need the words side by side.
LEADERS = {"manager", "director", "executive", "head", "lead", "leader", "partner", "president", "owner"}
# Between two words of a role, these name a different job: "Dental Administration Assistant".
OTHER_WORK = {"administration", "marketing", "recruitment", "executive", "account", "personal", "receptionist"}
SELLERS = {"representative", "consultant", "agent", "assistant", "associate", "specialist", "professional"}

PERSON = re.compile(r"(?:er|or|ist|ian|eer|person|yst|nurse|midwife|chef|cook|mechanic|paramedic|architect|accountant|"
                    r"consultant|attendant|clerk|surgeon|barista|guard|pilot|physician)$")
# "Teacher Aide" and "Doctor's Receptionist" are not teachers or doctors.
HELPERS = {"aide", "assistant", "offsider", "helper", "receptionist", "recruiter", "recruitment", "labourer",
           "secretary", "clerk", "administrator", "liaison"}
AFTER_ASSISTANT = {"manager", "director", "principal", "coordinator", "controller", "professor", "accountant", "buyer",
                   "engineer", "surveyor", "editor", "superintendent", "supervisor", "underwriter", "planner"}
AFTER = {
    "general practitioner": {"practice", "clinic", "surgery", "nurse"},
    "forklift": {"mechanic", "technician", "sale", "engineer", "fitter", "trainer"},
    "pilot": {"program", "project", "plant", "study"},
}
TECHNOLOGY = {
    "system", "network", "database", "data", "linux", "window", "server", "salesforce", "cloud", "it", "platform",
    "application", "infrastructure", "sap", "security", "cybersecurity", "sharepoint", "azure", "aws", "software",
    "enterprise", "technical", "technology", "integration", "business", "information", "domain", "solution",
    "digital", "ai", "ml", "devop", "product", "web", "api", "identity", "erp", "crm", "servicenow", "oracle",
}
# These still change the job from further back: "IT Services Administrator".
SYSTEMS = {"it", "system", "network", "database", "linux", "window", "server", "cloud", "software", "salesforce", "sap"}
# The word before can also change the job: a data warehouse has no forklifts.
BEFORE = {
    "nurse": {"veterinary", "dental"},
    "architect": TECHNOLOGY,
    "administrator": TECHNOLOGY - {"business"},
    "developer": {"business", "property", "land", "market", "curriculum", "partnership", "people", "organisational"},
    "security officer": {"information", "it", "network", "cloud", "data", "application", "chief"},
    "security guard": {"information"},
    "security": {"social"},
    "warehouse": {"data"}, "warehouse manager": {"data"}, "driver": {"device", "linux", "kernel", "gpu", "software"},
    "cleaner": {"data"}, "trainer": {"ai", "model"}, "tutor": {"ai"}, "coach": {"agile", "scrum"},
    "surgeon": {"tree"}, "builder": {"ai", "software", "product", "agent", "web"}, "agent": {"ai"},
    "carer": {"kinship", "foster"}, "server": {"sql", "web", "window"}, "care assistant": {"customer"},
    "teacher": {"swimming", "swim", "dance", "yoga", "pilates", "ballet", "driving"},
    "mechanic": {"refrigeration", "conditioning", "lift", "aircraft", "electrical", "elevator", "bicycle", "bike", "hvac"},
    "fitter": {"kitchen", "tyre", "electrical", "sprinkler", "glass", "pipe", "window", "exhaust", "carpet", "sign"},
    "machinist": {"sewing", "wood"}, "painter": {"spray", "automotive", "vehicle"}, "auditor": {"night"},
    "surveyor": {"quantity", "building", "marine"}, "buyer": {"media", "fashion", "retail"}, "porter": {"kitchen"},
    "banker": {"investment"}, "programmer": {"cnc", "plc"}, "counsellor": {"admission", "travel", "enrolment"},
}


@dataclass(frozen=True)
class Title:
    words: tuple[str, ...]
    gaps: tuple[int, ...]

    @cached_property
    def present(self) -> frozenset[str]:
        return frozenset(self.words)

    @cached_property
    def role(self) -> Title:
        """The same title without words about the level or the contract."""
        words, gaps, pending = [], [], NEXT
        for word, gap in zip(self.words, self.gaps):
            pending = max(pending, gap)
            if word not in TERMS:
                words.append(word)
                gaps.append(pending)
                pending = NEXT
        return self if len(words) == len(self.words) else Title(tuple(words), tuple(gaps))


def _singular(word: str) -> str:
    if word in PLURALS:
        return PLURALS[word]
    if len(word) < 4 or not word.endswith("s") or word in KEEP_S or word.endswith(("ss", "us", "is", "ics")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "ches", "shes", "xes")):
        return word[:-2]
    return word[:-1]


@lru_cache(maxsize=8192)
def _word(word: str) -> tuple[str, ...]:
    if word.endswith("men") and word[:-3] + "man" in WORDS:
        word = word[:-3] + "man"
    word = _singular(word)
    return tuple(WORDS.get(word, word).split())


def _phrase_table() -> dict[str, list[tuple[tuple[str, ...], tuple[str, ...]]]]:
    table = defaultdict(list)
    for phrase, meaning in PHRASES.items():
        words = tuple(part for word in phrase.split() for part in _word(word))
        table[words[0]].append((words, tuple(meaning.split())))
    for options in table.values():
        options.sort(key=lambda option: -len(option[0]))
    return dict(table)


_phrases = _phrase_table()
SHORT_NURSE = re.compile(r"(?<![\w.])EN(?![\w.])")
LEADING_ASSISTANT = re.compile(r"^\s*(EA|PA)\b(?=\s*(?:[-–—/(,|]|to\b|$))", re.I)


def _read(text: str) -> Title:
    if "&" in text:
        text = html.unescape(text)
    if "EN" in text and (not text.isupper() or len(text) < 12):
        # Only in capitals, because "en" is also an everyday word in several languages.
        text = SHORT_NURSE.sub("enrolled nurse", text)
    text = LEADING_ASSISTANT.sub(
        lambda match: "executive assistant" if match[1].upper() == "EA" else "personal assistant", text)
    text = re.sub(r"['’`]s\b", "", text)
    text = place_key(text)
    words: list[str] = []
    gaps: list[int] = []
    end, pending = 0, NEXT
    for match in WORD.finditer(text):
        between = text[end:match.start()]
        if between not in ("", " "):
            pending = max(pending, BREAK if BREAKS.search(between) else JOINED if re.search(r"[/&+]", between) else NEXT)
        end = match.end()
        word = match.group()
        if word in ARTICLES:
            continue
        if word in JOINING:
            pending = max(pending, JOINED)
            continue
        if word in LINKING:
            pending = BREAK
            continue
        for index, part in enumerate(_word(word)):
            words.append(part)
            gaps.append(NEXT if index else pending)
        pending = NEXT

    index = 0
    while index < len(words):
        for phrase, meaning in _phrases.get(words[index], ()):
            if tuple(words[index:index + len(phrase)]) == phrase:
                words[index:index + len(phrase)] = meaning
                gaps[index:index + len(phrase)] = [gaps[index], *[NEXT] * (len(meaning) - 1)]
                index += len(meaning) - 1
                break
        index += 1
    return Title(tuple(words), tuple(gaps))


@lru_cache(maxsize=16384)
def read_title(text: str) -> Title:
    return _read(text)


def role_phrase(text: str) -> str:
    """The words of a title or description in their common form, with a space on each side."""
    return f" {' '.join((read_title(text) if len(text) < 200 else _read(text)).words)} "


def names_another_job(role: tuple[str, ...], title: Title, start: int, end: int) -> bool:
    name = " ".join(role)
    changes = BEFORE.get(name, ())
    before = start
    while changes and before and title.gaps[before] == NEXT:
        before -= 1
        if title.words[before] in (changes if before == start - 1 else SYSTEMS.intersection(changes)):
            return True
    if end >= len(title.words) or title.gaps[end] != NEXT:
        return False
    following = title.words[end]
    if role[-1] == "assistant":
        return following in AFTER_ASSISTANT
    return following in AFTER.get(name, ()) or (following in HELPERS and bool(PERSON.search(role[-1])))


def _side_by_side(role: tuple[str, ...], title: Title) -> bool:
    size = len(role)
    return any(
        title.words[start:start + size] == role and not names_another_job(role, title, start, start + size)
        for start in range(len(title.words) - size + 1)
    )


def _turned_around(role: tuple[str, ...], title: Title, reach: int) -> bool:
    """Match "Nurse - Registered" and "Graduate Engineer, Civil"."""
    words, gaps = title.words, title.gaps
    for cut in range(1, len(role)):
        front, back = role[:cut], role[cut:]
        for start in range(len(words) - len(role) + 1):
            if words[start:start + len(back)] != back:
                continue
            if start and gaps[start] == NEXT and words[start - 1] not in GENERAL:
                continue
            after = start + len(back)
            for at in range(after, min(after + reach, len(words) - cut + 1)):
                ends = at + cut == len(words) or gaps[at + cut] != NEXT
                if words[at:at + cut] == front and (ends or (gaps[at] and front[-1] not in COMMON)):
                    return True
    return False


def _with_words_between(role: tuple[str, ...], title: Title) -> bool:
    """Match "Registered Mental Health Nurse" and "Civil / Structural Engineer"."""
    words, gaps = title.words, title.gaps
    for start, word in enumerate(words):
        if word != role[0]:
            continue
        at = start
        for wanted in role[1:]:
            try:
                at = words.index(wanted, at + 1)
            except ValueError:
                return False
        inside = gaps[start + 1:at + 1]
        if at - start - len(role) + 1 > 3 or BREAK in inside:
            continue
        if role[0] in COMMON and any(
                gap == JOINED and words[start + place] not in role for place, gap in enumerate(inside)):
            continue  # Business Continuity & Risk Analyst
        between = {w for w in words[start + 1:at] if w not in role}
        blocked = OTHER_WORK if role[-1] in SELLERS else OTHER_WORK | {"sale"}
        if (JOINED in inside or (role[-1] not in LEADERS and not between & blocked)) \
                and not names_another_job(role, title, start, at + 1):
            return True
    return False


class RoleMatcher:
    """Find titles for any of the roles searched for, or for another name of the same job."""

    def __init__(self, roles: Iterable[str], other_names: Iterable[str] = ()):
        self.roles: dict[str, dict[tuple[str, ...], bool]] = defaultdict(dict)
        for names, typed in ((other_names, False), (roles, True)):
            for name in names:
                if words := read_title(name).words:
                    self.roles[words[-1]][words] = typed
        # Most titles are still the same in the next scan.
        self.matches = lru_cache(maxsize=65536)(self._matches)

    @property
    def phrases(self) -> list[str]:
        return [f" {' '.join(words)} " for options in self.roles.values() for words in options]

    def _matches(self, title: str) -> bool:
        full = read_title(title)
        for version in (full,) if full.role is full else (full, full.role):
            for last in version.present & self.roles.keys():
                for role, typed in self.roles[last].items():
                    if len(role) > 1 and not version.present.issuperset(role):
                        continue
                    if _side_by_side(role, version):
                        return True
                    if len(role) > 1 and (_turned_around(role, version, 3 if typed else 1)
                                          or typed and _with_words_between(role, version)):
                        return True
        return False
