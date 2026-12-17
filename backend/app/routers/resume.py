import re
import subprocess
import unicodedata
from collections import Counter
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.etree import ElementTree
from zipfile import ZipFile

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel
from pypdf import PdfReader

from app.schemas import CandidateProfile

router = APIRouter(prefix="/api/resume", tags=["resume"])
LIMIT = 5 * 1024 * 1024
EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_{}|~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", re.I)
PHONE = re.compile(r"(?<![\w+])\+?(?:\(\d{1,4}\)|\d)[\d(). \t-]*\d(?!\w)")
SECTION_HEADINGS = {
    "Education": r"(?:(?:academic|educational|professional) )?(?:education|qualifications|degrees?|academic background)",
    "Experience or projects": (
        r"(?:(?:work|professional|relevant|employment|research|volunteer|selected) )?"
        r"(?:experience(?: (?:and|&) projects)?|employment(?: history)?|projects?|internships?|work history)"
    ),
    "Skills": r"(?:(?:technical|professional|core|key) )?(?:skills|technologies|competencies|tools|tech stack)",
}
OTHER_HEADINGS = re.compile(
    r"(?:professional |career |personal )?(?:summary|profile|objective)|"
    r"certifications?(?: and training)?|awards(?: and (?:honours|honors))?|achievements|"
    r"publications|languages|interests|references|volunteering|activities",
    re.I,
)
PROFILE_HEADINGS = {
    **SECTION_HEADINGS,
    "Summary": r"(?:(?:professional|career|personal) )?(?:summary|profile|objective)",
    "Target roles": r"(?:target|desired|preferred) (?:roles?|positions?|job titles?)|career interests",
}


class CandidateProfileDraft(BaseModel):
    profile: CandidateProfile
    review_extraction: bool


def extract_text(data: bytes, suffix: str) -> str:
    if suffix == ".txt":
        return data.decode("utf-8-sig")
    if suffix == ".docx":
        with ZipFile(BytesIO(data)) as doc:
            part = doc.getinfo("word/document.xml")
            if part.file_size > LIMIT:
                raise ValueError()
            root = ElementTree.fromstring(doc.read(part))
            return "\n".join("".join(p.itertext()) for p in root.findall(".//{*}p"))
    raise ValueError()


# PyMuPDF must not process simultaneous requests in different threads.
_pdf_lock = Lock()


def read_mupdf(data: bytes) -> str:
    with _pdf_lock:
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            return "\n".join(page.get_text() for page in doc)


def read_plumber(data: bytes) -> str:
    import pdfplumber

    with pdfplumber.open(BytesIO(data)) as doc:
        return "\n".join(page.extract_text() or "" for page in doc.pages)


def read_poppler(data: bytes) -> str:
    result = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", "-", "-"],
        input=data, capture_output=True, timeout=15, check=True,
    )
    return result.stdout.decode("utf-8")


PDF_PARSERS = {"PyMuPDF": read_mupdf, "pdfplumber": read_plumber, "Poppler": read_poppler}


def collect_sections(text: str, patterns: dict[str, str], limit: int) -> tuple[dict[str, list[str]], dict[str, str]]:
    sections: dict[str, list[str]] = {section: [] for section in patterns}
    headings: dict[str, str] = {}
    active_section = None
    for raw_line in text.splitlines():
        line = " ".join(raw_line.strip(" \t•").split())
        if not line:
            continue
        label, _, inline_text = line.partition(":")
        heading = label.strip()
        section = next(
            (name for name, pattern in patterns.items() if re.fullmatch(pattern, heading, re.I)),
            None,
        )
        if section:
            active_section = section
            headings[section] = heading
            line = inline_text.strip()
        elif OTHER_HEADINGS.fullmatch(heading) or any(
            re.fullmatch(pattern, heading, re.I) for pattern in PROFILE_HEADINGS.values()
        ):
            active_section = None
        if active_section and line and len(sections[active_section]) < limit and line not in sections[active_section]:
            sections[active_section].append(line)
    return sections, headings


def section_findings(text: str) -> dict[str, list[str]]:
    sections, headings = collect_sections(text, SECTION_HEADINGS, 4)
    for section, pattern in SECTION_HEADINGS.items():
        if sections[section]:
            sections[section] = [line if len(line) <= 180 else line[:179].rstrip() + "…" for line in sections[section]]
        else:
            match = re.search(rf"\b(?:{pattern})\b", text, re.I)
            if match:
                sections[section].append(headings.get(section, match.group()))
    return sections


def inspect_text(text: str) -> tuple[dict[str, bool], dict[str, list[str]]]:
    word_count = len(text.split())
    findings = {
        "Readable text": [f"{word_count:,} {'word' if word_count == 1 else 'words'} extracted"] if text else [],
        "Email address": list(dict.fromkeys(EMAIL.findall(text)))[:5],
        "Phone number": list(dict.fromkeys(
            number for number in PHONE.findall(text)
            if 9 <= sum(char.isdecimal() for char in number) <= 15
        ))[:5],
        **section_findings(text),
    }
    checks = {section: bool(values) for section, values in findings.items()}
    checks["Readable text"] = word_count >= 50
    return checks, findings


def compare_pdf(data: bytes) -> tuple[dict[str, str], dict[str, str]]:
    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 20:
        raise ValueError()
    texts = {}
    errors = {}
    for name, parse in PDF_PARSERS.items():
        try:
            text = parse(data).strip()
            if text:
                texts[name] = text
            else:
                errors[name] = "No text extracted"
        except (FileNotFoundError, ImportError):
            errors[name] = "Unavailable"
        except subprocess.TimeoutExpired:
            errors[name] = "Timed out"
        except Exception:
            errors[name] = "Could not read PDF"
    return texts, errors


def read_resume(file: UploadFile) -> tuple[dict[str, str], dict[str, str], bool]:
    data = file.file.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise HTTPException(413, "Choose a file under 5 MB.")
    suffix = Path(file.filename or "").suffix.lower()
    try:
        if suffix != ".pdf":
            return {"Document": extract_text(data, suffix).strip()}, {}, False
        texts, errors = compare_pdf(data)
        return texts, errors, True
    except Exception as exc:
        raise HTTPException(422, "Choose a readable DOCX, UTF-8 text file or unlocked PDF up to 20 pages.") from exc


def normalized_extract(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


@router.post("/check")
def check_resume(file: UploadFile):
    texts, errors, is_pdf = read_resume(file)
    if not is_pdf:
        text = texts["Document"]
        checks, findings = inspect_text(text)
        return {"checks": checks, "findings": findings, "text": text[:30000], "comparison": None}

    normalized = {name: normalized_extract(text) for name, text in texts.items()}
    text_differs = len(set(normalized.values())) > 1
    shared_text = next(iter(texts.values()), "") if not text_differs else ""
    checks, findings = inspect_text(shared_text)
    reports = []
    if text_differs:
        for name, text in texts.items():
            parser_checks, parser_findings = inspect_text(text)
            reports.append({
                "name": name,
                "words": len(text.split()),
                "text": text[:30000],
                "checks": parser_checks,
            })
            for section, values in parser_findings.items():
                findings[section] = list(dict.fromkeys([*findings[section], *values]))[:5]
        checks = {
            section: all(report["checks"][section] for report in reports)
            for section in checks
        }

    return {
        "checks": checks,
        "findings": findings,
        "text": shared_text[:30000],
        "comparison": {
            "agreement": "incomplete" if errors else "differ" if text_differs else "agree",
            "reports": reports,
            "errors": errors,
        },
    }


def remove_contact_details(line: str) -> str:
    line = EMAIL.sub("", line)
    line = re.sub(r"(?:https?://|www\.)\S+", "", line, flags=re.I)
    line = PHONE.sub(
        lambda match: "" if 9 <= sum(char.isdecimal() for char in match.group()) <= 15 else match.group(),
        line,
    )
    return " ".join(line.split()).strip(" ·|,;")


def profile_items(lines: list[str]) -> list[str]:
    values: dict[str, str] = {}
    for line in lines:
        for value in re.split(r"[,;|•]", line):
            value = value.strip(" -–·")
            if value and len(value) <= 120:
                values.setdefault(value.casefold(), value)
    return list(values.values())[:40]


@router.post("/profile-draft")
def draft_candidate_profile(file: UploadFile) -> CandidateProfileDraft:
    texts, errors, is_pdf = read_resume(file)
    extracts = [text for text in texts.values() if text]
    if not extracts:
        raise HTTPException(422, "No text was extracted. Try a file with selectable text.")

    agreement = Counter(normalized_extract(text) for text in extracts)
    # Prefer the extraction supported by the most parsers, then use parser order to break ties.
    text = max(extracts, key=lambda candidate: agreement[normalized_extract(candidate)])
    sections, headings = collect_sections(text[:30000], PROFILE_HEADINGS, 12)
    for section, lines in sections.items():
        sections[section] = [cleaned for line in lines if (cleaned := remove_contact_details(line))]

    blocks = []
    for section in ("Summary", "Education", "Experience or projects"):
        lines = sections[section][:4]
        if lines:
            prefix = "" if section == "Summary" else section + "\n"
            blocks.append(prefix + "\n".join(lines))
    if not headings:
        lines = (remove_contact_details(line) for line in text[:30000].splitlines())
        blocks = [line for line in lines if len(line) >= 35][:6]
    profile = CandidateProfile(
        candidate_summary="\n\n".join(blocks)[:4000],
        candidate_skills=profile_items(sections["Skills"]),
        target_roles=profile_items(sections["Target roles"]),
    )
    return CandidateProfileDraft(
        profile=profile,
        review_extraction=is_pdf and (len(agreement) > 1 or bool(errors)),
    )
