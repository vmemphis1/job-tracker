"""Work out how much experience a job asks for, in any profession."""
from __future__ import annotations

import re
from typing import Literal

from app.services.occupations import open_to_beginners

Level = Literal["graduate", "entry", "beginner", "internship", "experienced", "unstated"]
EARLY: tuple[Level, ...] = ("graduate", "entry", "beginner")

# Titles are matched in any case. An ad is long, so its patterns expect lower case letters, which is twice as fast.
NUMBERS = "zero one two three four five six seven eight nine ten".split()
NUMBER = re.compile(r"\b(" + "|".join(NUMBERS) + r")\b(?=\s*\+?\s*(?:years?|months?))")
YEARS = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:(?:[-–—]|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b[’']?s?")
# Law firms ask for "3 years PQE" and hospitals for "2 years post registration".
YEARS_AFTER = re.compile(
    r"^\+?\s*(of\s+)?([\w/&-]+\s+){0,3}?(experience|building|working|developing|designing|"
    r"shipping|writing|programming|coding|engineering|professional|industry|hands-on|pqe|pae|"
    r"post[- ]?(?:qualification|qualified|admission|registration|graduate|trade)|"
    r"in\b|with\b|as\b|at\b)"
)
# A "three year graduate program" is how long the job runs.
DURATION = re.compile(
    r"^\s*(?:[\w-]+\s+){0,3}?(?:apprenticeship|traineeship|cadetship|program(?:me)?|contract|placement|rotation|agreement|"
    r"tenure|appointment)s?\b(?!\s+(?:manag|administ|deliver|coordinat|negotiat|experience|law))"
)
# "Clay spent 18 years at Google" introduces someone, but "you have spent 5 years in sales" asks for it.
OTHER_YEARS = re.compile(r"(?:\b(?:last|past|within|over the|during the|more than a)|(?<!ve )\bspent(?: over| nearly| almost)?)\s*$")
# After a larger number, a smaller one is part of it, as in 5 years in sales, including 2 in retail.
ALTERNATIVE = re.compile(r"\bor\b|\bmaster|\bph\.?d|\bm\.?s\b|\bdegree|\bprefer|\bbonus|\bnice to have")
MONTHS = re.compile(r"\b(\d{1,2})\s*\+?\s*months?\b[’']?\s*(?:of\s+)?(?:(?!contract|fixed|term)[\w/&-]+\s+){0,3}?experience\b")

GRADUATE_TITLE = re.compile(
    r"\b(?:grad(?:uate)?s?(?! (?:programs?|programmes?|recruitment) (?:manager|lead|coordinator|advis[eo]r|officer|specialist))|"
    r"university (?:hire|recruit)|campus hire|class of 20\d\d)\b", re.I,
)
GRADUATE_AD = re.compile(
    r"\b(?:(?:recent|new|fresh)[- ](?:\w+ ){0,2}grad(?:uate)?s?|"
    r"grad(?:uate)? (?:program(?:me)?|intake|scheme|role|position|opportunit(?:y|ies)|cohort)s?|"
    r"graduates? (?:are )?(?:welcome|encouraged|invited)|(?:recently|newly) graduated|"
    r"(?:graduating|graduation date) (?:in |between |by |of )?(?:\w+ )?20\d\d)\b"
)
PROGRAM_TITLE = re.compile(
    r"\b(?:grad(?:uate)?s? (?:program(?:me)?|scheme|intake|cohort|opportunit(?:y|ies)|rotations?)s?|"
    r"(?:technology|tech|digital|engineering|it) grad(?:uate)?s?)\b", re.I,
)

# Each profession has its own way to say that someone new is welcome.
NEWCOMER = (
    r"entry[\s‐‑–—-]*level|early[\s‐‑–—-]+careers?|school leavers?|newly (?:qualified|registered|admitted|graduated)|"
    r"(?:beginning|first[- ]year|graduate) teachers?|transition to (?:professional )?practice|"
    r"first[- ]year (?:solicitor|nurse)s?|pre[- ]registration pharmacist|provisional(?:ly registered)? psychologist|"
    r"0 ?[-–] ?2 years?"
)
ENTRY_TITLE = re.compile(
    rf"\b(?:{NEWCOMER}|junior|jnr|jr|trainee(?:ship)?s?|apprentice(?:ship)?s?|cadet(?:ship)?s?|level 1|engineer i|"
    r"assistant accountant|(?<!senior )associate (?:[\w&/-]+ ){0,2}(?:engineer|developer|analyst|consultant|scientist|"
    r"designer|product manager))\b", re.I,
)
# "Completed an apprenticeship" is a requirement, but "apprenticeship available" is an invitation.
ENTRY_AD = re.compile(
    rf"\b(?:{NEWCOMER}|(?:an?|as|this|our|next) junior|junior[- ](?:role|position|level|opportunit(?:y|ies))|"
    r"(?:apprentice|trainee|cadet)(?:ship)? (?:role|position|opportunit(?:y|ies)|available|wanted|required|program)|"
    r"(?:commence|start|begin|undertake)(?:ing)? (?:an?|your|this) (?:[\w-]+ ){0,3}(?:apprentice|trainee|cadet)(?:ship)?|"
    r"as (?:an?|our) (?:[\w-]+ ){0,2}(?:apprentice|trainee|cadet)|"
    r"no (?:prior |previous )?(?:\w+ )?experience (?:is )?(?:required|necessary|needed)|no experience\W+no (?:worries|problem)|"
    r"(?:prior |previous )?experience (?:is )?not (?:required|necessary|needed|essential)|"
    r"(?:full|on[- ]the[- ]job) training (?:is |will be )?(?:provided|given|available)|"
    r"we(?:['’]ll| will) (?:train|teach) you|your first job|(?:kick[- ]?)?start(?:ing)? your career)\b"
)
# "You will mentor junior staff" describes the team rather than the job.
TEAM = re.compile(
    r"\b(?:mentor|supervis|coach|oversee|manag|lead|train|guid)(?:e|es|s|ing)?\s+(?:[\w-]+\s+){0,3}?"
    r"(?:trainees?|apprentices?|cadets?|graduates?|juniors?|early[- ]career|entry[- ]level|new grads?)\b"
)
INTERNSHIP = re.compile(
    r"\b(?:intern(?:ship)?s?|vacationer|vacation (?:program|student|work)|undergraduate|penultimate|"
    r"student (?:nurse|teacher|placement)|clerkship|work experience)\b", re.I,
)
# An intern pharmacist or a provisional psychologist has already graduated.
PAID_INTERNSHIP = re.compile(
    r"\b(?:(?:pharmacist|medical|psychologist|doctor) intern|intern (?:pharmacist|doctor|psychologist)|"
    r"provisional(?:ly registered)? psychologist)\b", re.I,
)
SENIOR_TITLE = re.compile(
    # A staff engineer is senior, unlike a staff nurse, a staff accountant or a member of technical staff.
    r"\b(?:senior|snr|sr\.?|(?<!technical )staff ?\+? (?:\w[\w&/+-]* ){0,4}?(?:engineer|developer|scientist|designer|"
    r"architect|researcher)|staff specialist|principal|lead(?! gen)|leader|leading (?:hand|(?:\w+ )?teacher)|"
    r"director|head (?:of|chef|teacher|coach|baker|gardener|receptionist|barista|bartender|waiter)|executive chef|"
    r"sous chef|chief|mid[- ]level|experienced|managers?|supervisor|superintendent|fore(?:man|person)|in charge)\b", re.I,
)
# The grades above a registered nurse in Australia, unless an ad is also open to others.
SENIOR_NURSE = re.compile(
    r"^(?!.*\b(?:(?:registered|enrolled) (?:nurse|midwife)|or)\b).*\b(?:(?:clinical|specialist) (?:nurse|midwife)|"
    r"(?:nurse|midwife) (?:practitioner|consultant|specialist|educator|navigator))\b", re.I,
)
# These look after cases, clients or properties rather than people, so the title alone does not show seniority.
ORDINARY_MANAGER = re.compile(
    r"\b(?:case|property|accounts?|office|social media|community|customer success|client(?: success| services)?|"
    r"product|project|duty|assistant(?: [\w-]+)?|category|strata|relationship|candidate|leasing|content|brand|"
    r"territory|shift|events?|crew|tenancy|portfolio|claims|campaign) managers?\b|\bfuneral director\b", re.I,
)
SENIOR_LABEL = re.compile(r"\b(?:mid[- ]senior|director|executive)\b", re.I)
ASKS_EXPERIENCE = re.compile(
    r"\b(?:previous|prior|proven|demonstrated|demonstrable|relevant|extensive|solid|strong|similar|significant|minimum)\b"
    r"[^.;\n]{0,50}\bexperience\b|"
    r"\bexperience\b[^.;\n]{0,50}\b(?:essential|required|necessary|mandatory|a must|needed)\b|"
    r"\bmust have\b[^.;\n]{0,50}\bexperience\b|\bexperienced (?!team|staff|colleagues|professionals|mentors)"
)
# What a shop or cafe gives its visitors is not what it asks of its staff.
SERVICE = re.compile(r"\b(?:customer|guest|shopping|dining|user|member|patient|employee|client|student|visitor|in-store) experiences?\b")
OPTIONAL = re.compile(r"\b(?:prefer(?:red|able|ably)?|desir(?:ed|able)|advantage(?:ous)?|bonus|a plus|favourabl[ey]|highly regarded|not)\b")


def years_required(desc: str | None) -> int | None:
    """The smallest number of years an advertisement asks for."""
    text = (desc or "").lower()
    if not any(word in text for word in ("year", "yr", "month")):
        return None
    best: int | None = None
    previous, previous_end = 0, 0
    text = NUMBER.sub(lambda match: str(NUMBERS.index(match.group())), text)
    for m in YEARS.finditer(text):
        tail = text[m.end(): m.end() + 60]
        if re.match(r"^\s*ago\b", tail) or DURATION.match(tail):
            continue
        before = text[max(0, m.start() - 50):m.start()]
        if OTHER_YEARS.search(before):
            continue
        if _optional(before, tail):
            continue
        if re.search(r"\b(?:degree|university|study|education|business|school|college)\b", tail[:30]) and "experience" not in tail[:30]:
            continue
        if not YEARS_AFTER.match(tail) and not re.search(r"experience.{0,16}$", before):
            continue
        n = int(m.group(1))
        if n > 20:
            continue
        part = n < previous and m.start() - previous_end <= 150 and not ALTERNATIVE.search(text, previous_end, m.start())
        previous_end = m.end()
        if not part:
            previous = n
            best = n if best is None else min(best, n)
    if best is None:
        months = [int(m.group(1)) // 12 for m in MONTHS.finditer(text)
                  if not _optional(text[max(0, m.start() - 50):m.start()], text[m.end():m.end() + 60])]
        best = min(months, default=None)
    return best


def _optional(before: str, after: str) -> bool:
    return bool(
        re.search(r"(preferred|desirable|bonus|optional|nice to have|up to|at most|less than|maximum|no more than)[\s:,-]*$", before)
        or re.search(r"\b(preferred|optional|desirable|a plus|not required|nice to have|bonus)\b", re.split(r"[.;\n]", after)[0])
    )


def senior_title(title: str) -> bool:
    return bool(SENIOR_TITLE.search(ORDINARY_MANAGER.sub(" ", title)) or SENIOR_NURSE.search(title))


def asks_for_experience(description: str) -> bool:
    description = SERVICE.sub(" ", description.lower())
    return any(not OPTIONAL.search(match.group() + re.split(r"[.;\n]", description[match.end():match.end() + 40])[0])
               for match in ASKS_EXPERIENCE.finditer(description))


def level_from_title(title: str, label: str = "") -> Level | None:
    """Some titles settle the level whatever the rest of the ad says."""
    if INTERNSHIP.search(f"{title} {label}") and not (GRADUATE_TITLE.search(title) or PAID_INTERNSHIP.search(title)):
        return "internship"
    if senior_title(title) and not (GRADUATE_TITLE.search(title) or _entry_title(title)):
        return "experienced"
    return None


def _entry_title(title: str) -> bool:
    return bool(ENTRY_TITLE.search(title) or PAID_INTERNSHIP.search(title))


def experience_level(title: str, description: str, years: int | None, label: str = "") -> Level:
    """Classify an advertisement. The title counts most, then the years asked for, then the wording of the ad."""
    if level := level_from_title(title, label):
        return level
    if years is not None and years > 2:
        return "experienced"
    about_the_job = TEAM.sub(" ", description.lower())
    if GRADUATE_TITLE.search(f"{title} | {label}") or ("grad" in about_the_job and GRADUATE_AD.search(about_the_job)):
        return "graduate"
    if years is not None or _entry_title(title) or ENTRY_TITLE.search(label) or ENTRY_AD.search(about_the_job):
        return "entry"
    if SENIOR_LABEL.search(label):
        return "experienced"
    if open_to_beginners(title) and not asks_for_experience(description):
        return "beginner"
    return "unstated"


def suits(wanted: str, level: Level, title: str, include_unstated: bool = False) -> bool:
    if wanted == "any":
        return True
    if level == "unstated":
        return include_unstated or (wanted == "experienced" and bool(ORDINARY_MANAGER.search(title)))
    if wanted == "experienced":
        return level == "experienced"
    return level == "graduate" or (wanted == "entry_level" and level in EARLY)
