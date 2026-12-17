from __future__ import annotations

from app.schemas import LlmConfig, RegionRule, ScheduleConfig, SearchProfile


def default_search_profile() -> SearchProfile:
    return SearchProfile(
        candidate_name="",
        candidate_summary=(
            "Early-career software / AI / data / quantitative candidate looking for graduate "
            "and entry-level engineering, machine learning, research, and technical roles."
        ),
        candidate_skills=["Python", "TypeScript", "SQL", "PyTorch", "Software Engineering", "Data Science"],
        target_roles=[
            "Software Engineer",
            "Machine Learning Engineer",
            "AI Research Engineer",
            "Quantitative Developer",
            "Data Scientist",
        ],
        regions=[
            RegionRule(
                id="us",
                name="United States",
                short_label="US",
                patterns=[
                    "united states", r"\bUSA?\b", "new york", r"\bnyc\b", "san francisco",
                    "bay area", "chicago", "seattle", "boston", "austin", "washington",
                    r"\bD\.?C\.?\b", "palo alto", "mountain view", "menlo park", "los angeles",
                    "denver", "miami", "atlanta", "philadelphia", "bala cynwyd", "stamford",
                    "greenwich", "jersey city", "princeton", "costa mesa", "irvine", "san diego",
                    "san jose", "sunnyvale", "redmond", "bellevue", "pittsburgh", "houston",
                    "dallas", "arlington", "reston", "herndon", "mclean", "el segundo",
                    "hawthorne", "san mateo", "oakland", "berkeley", "cambridge, ma",
                    r",\s*(CA|NY|IL|WA|TX|MA|CO|VA|GA|FL|CT|NJ|PA|DC|MD|NC|OR|UT|AZ|OH|MI|MN)\b",
                ],
                max_years_early=2,
                max_years_open=1,
                priority_boost=0,
                watch_note="",
                remote_global=False,
            ),
            RegionRule(
                id="uk",
                name="United Kingdom",
                short_label="UK",
                patterns=["london", "united kingdom", r"\bUK\b", r"\bGB\b", "england"],
                max_years_early=2,
                max_years_open=1,
                priority_boost=0,
                watch_note="",
                remote_global=False,
            ),
            RegionRule(
                id="australia",
                name="Australia",
                short_label="Australia",
                patterns=[
                    "australia", "sydney", "melbourne", "brisbane", "queensland", r"\bqld\b",
                    "gold coast", "sunshine coast", "toowoomba", "ipswich", "canberra",
                    "adelaide", "perth", "hobart", "darwin", r"\bnsw\b", r"\bvic\b", r"\bact\b",
                    "wollongong", "geelong", r"\bAU\b", r"\bAUS\b",
                ],
                max_years_early=2,
                max_years_open=2,
                priority_boost=0,
                watch_note="",
                remote_global=False,
            ),
            RegionRule(
                id="remote",
                name="Remote",
                short_label="Remote",
                patterns=[],
                max_years_early=2,
                max_years_open=1,
                priority_boost=0,
                watch_note="Remote: verify time-zone and country eligibility.",
                remote_global=True,
            ),
        ],
        role_include_keywords=[
            "software", "developer", "machine learning", r"\bML\b", r"\bAI\b", r"\bLLM",
            "deep learning", "research engineer", "researcher", "research scientist",
            "data scien", "data engineer", "quant", "forward deployed", "deployment strategist",
            "technical staff", r"full[- ]?stack", r"back[- ]?end", r"front[- ]?end",
            "platform", "infrastructure", r"\bevals?\b", "evaluation", "safety",
            "product engineer", "applied scientist", "trader", "trading",
            "security engineer", "systems engineer", "graduate", "new grad",
        ],
        role_exclude_keywords=[
            "recruit", "talent", "sales", "account executive", "account manager", "counsel",
            "legal", "paralegal", "marketing", "designer", "people partner", r"\bHR\b",
            "payroll", r"tax\b", "accountant", "executive assistant", "office manager",
            "facilities", "technician", "mechanic", "machinist", "welder", "assembler",
            "electrician", "nurse", "clinical", "customer success", "support specialist",
            "business development", "communications", "writer", "editor", "procurement",
            "buyer", "supply chain", "logistics", "warehouse", "chef", "cook",
            "security officer", "guard", "hardware", "mechanical", "electrical", "fluid",
            "fuel", "mass properties", "mechanisms", "optical", "manufacturing", "quality",
            "support", "operations", "sourcer", r"\btest\b", r"\bRF\b", "antenna",
            "propulsion", "structures", "thermal", r"\bGNC\b", "avionics", r"\bASIC\b",
            "FPGA", "firmware", "design verification", "integration engineer", "space imaging",
            "aircraft", "missiles?", "solutions engineer", "customer", "field engineer",
            r"\bGRC\b", "health", "system safety", "flight", "tutor", "supervisor",
            "annotat", "data collection", "civil", "structural", "chemical",
            "process engineer", "construction",
        ],
        exclude_senior_titles=True,
        senior_keywords=[
            "senior", r"\bsr\.?\b", r"(?<!technical )\bstaff\b", "principal", r"\blead\b",
            "manager", "director", "head of", r"\bvp\b", "vice president", "chief",
            r"\bII\b", r"\bIII\b", r"\bIV\b", r"\b[2-9]\b(?!\d)", r"level [2-9]",
            "expert", "distinguished",
        ],
        early_strong_keywords=[
            r"(?<!under)graduate", r"\bgrad\b", "new grad", "new college", "university",
            "campus", r"entry[- ]level", r"\bentry\b", "junior", r"early[- ]career",
            "apprentice", "resident", "residency", "fellow", "rotational", "2026", "2027",
            r"\b(I|1)\b$", r"engineer i\b", "level 1", "associate product manager", r"\bAPM\b",
        ],
        early_weak_keywords=[r"\bassociate\b", "analyst"],
        exclude_internships=True,
        exclude_phd_required=True,
        exclude_later_grad_programs=True,
        top_sectors=["AI lab", "AI evaluation", "Trading / quant", "Defence tech", "Defence tech / data"],
        excluded_employers=[],
    )


def default_llm_config() -> LlmConfig:
    return LlmConfig(
        enabled=False,
        provider="openai",
        base_url="",
        model="gpt-4o-mini",
        api_key="",
        auto_assess_new_finds=False,
    )


def default_schedule_config() -> ScheduleConfig:
    return ScheduleConfig(
        enabled=False,
        days_of_week=[0, 3],  # Monday & Thursday
        hour=8,
        minute=0,
        include_jobs=True,
        include_phd=False,
        auto_assess_ai=False,
    )
