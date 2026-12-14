from __future__ import annotations

import re
from typing import Dict, Set
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "trk",
    "source",
    "v",
}

COMPANY_LEGAL_SUFFIXES = re.compile(
    r"\b(pvt\.?\s*ltd\.?|private\s+limited|limited|ltd\.?|inc\.?|incorporated|"
    r"llc|l\.l\.c\.?|corp\.?|corporation|co\.?|gmbh|plc|llp)\b",
    re.IGNORECASE,
)

LOCATION_ALIASES: Dict[str, str] = {
    "bengaluru": "bangalore",
    "bangalore urban": "bangalore",
    "bombay": "mumbai",
    "gurugram": "gurgaon",
    "new delhi": "delhi",
    "ncr": "delhi ncr",
    "delhi ncr": "delhi ncr",
    "nyc": "new york",
    "new york city": "new york",
    "sf": "san francisco",
    "bay area": "san francisco",
    "hyd": "hyderabad",
    "blr": "bangalore",
    "uk": "united kingdom",
    "usa": "united states",
    "us": "united states",
}

TITLE_ABBREVIATIONS: Dict[str, str] = {
    "sr": "senior",
    "sr.": "senior",
    "jr": "junior",
    "jr.": "junior",
    "dev": "developer",
    "eng": "engineer",
    "engr": "engineer",
    "swe": "software engineer",
    "sde": "software development engineer",
    "fe": "frontend",
    "be": "backend",
    "fs": "full stack",
    "fullstack": "full stack",
    "full-stack": "full stack",
    "ml": "machine learning",
    "ai": "artificial intelligence",
    "pm": "product manager",
}

# Canonical skill name -> pattern aliases
SKILL_CANONICAL_PATTERNS: Dict[str, list[str]] = {
    "Python": [r"\bpython\b", r"\bpython3\b"],
    "JavaScript": [r"\bjavascript\b", r"\bjs\b", r"\becmascript\b", r"\bes6\b"],
    "TypeScript": [r"\btypescript\b", r"\bts\b"],
    "React": [r"\breact\.?js\b", r"\breact\b", r"\breactjs\b"],
    "Next.js": [r"\bnext\.?js\b", r"\bnextjs\b"],
    "Node.js": [r"\bnode\.?js\b", r"\bnodejs\b"],
    "Vue.js": [r"\bvue\.?js\b", r"\bvuejs\b", r"\bvue\b"],
    "Angular": [r"\bangular\b", r"\bangularjs\b"],
    "HTML": [r"\bhtml5?\b"],
    "CSS": [r"\bcss3?\b"],
    "Tailwind CSS": [r"\btailwind\s*css\b", r"\btailwindcss\b", r"\btailwind\b"],
    "Redux": [r"\bredux\b"],
    "GraphQL": [r"\bgraphql\b"],
    "REST APIs": [r"\brest\s*apis?\b", r"\brestful\b", r"\brest\b"],
    "SQL": [r"\bsql\b"],
    "PostgreSQL": [r"\bpostgres(?:ql)?\b"],
    "MySQL": [r"\bmysql\b"],
    "MongoDB": [r"\bmongo(?:db)?\b"],
    "Redis": [r"\bredis\b"],
    "NoSQL": [r"\bnosql\b"],
    "AWS": [r"\baws\b", r"\bamazon\s+web\s+services\b"],
    "Azure": [r"\bazure\b", r"\bmicrosoft\s+azure\b"],
    "GCP": [r"\bgcp\b", r"\bgoogle\s+cloud(?:\s+platform)?\b"],
    "Docker": [r"\bdocker\b"],
    "Kubernetes": [r"\bkubernetes\b", r"\bk8s\b"],
    "Terraform": [r"\bterraform\b"],
    "CI/CD": [r"\bci\s*/?\s*cd\b", r"\bgithub\s+actions\b", r"\bjenkins\b"],
    "Git": [r"\bgit\b", r"\bgithub\b", r"\bgitlab\b"],
    "Java": [r"\bjava\b"],
    "Spring Boot": [r"\bspring\s*boot\b", r"\bspringboot\b"],
    "Go": [r"\bgolang\b", r"\bgo\s+language\b"],
    "Rust": [r"\brust\b"],
    "C#": [r"\bc#\b", r"\bcsharp\b"],
    ".NET": [r"\.net\b", r"\bdotnet\b", r"\basp\.net\b"],
    "C++": [r"\bc\+\+\b", r"\bcpp\b"],
    "FastAPI": [r"\bfastapi\b"],
    "Django": [r"\bdjango\b"],
    "Flask": [r"\bflask\b"],
    "Express.js": [r"\bexpress\.?js\b", r"\bexpress\b"],
    "Microservices": [r"\bmicroservices?\b"],
    "Apache Kafka": [r"\bkafka\b", r"\bapache\s+kafka\b"],
    "Apache Spark": [r"\bspark\b", r"\bpyspark\b"],
    "LangChain": [r"\blangchain\b"],
    "LangGraph": [r"\blanggraph\b"],
    "LLMs": [r"\bllms?\b", r"\blarge\s+language\s+models?\b", r"\bgen\s*ai\b", r"\bgenerative\s+ai\b"],
    "Machine Learning": [r"\bmachine\s+learning\b"],
    "Deep Learning": [r"\bdeep\s+learning\b"],
    "PyTorch": [r"\bpytorch\b"],
    "TensorFlow": [r"\btensorflow\b"],
    "Pandas": [r"\bpandas\b"],
    "Scikit-learn": [r"\bscikit-?learn\b", r"\bsklearn\b"],
    "Jest": [r"\bjest\b"],
    "Cypress": [r"\bcypress\b"],
    "Playwright": [r"\bplaywright\b"],
    "Webpack": [r"\bwebpack\b"],
    "Vite": [r"\bvite\b"],
    "Linux": [r"\blinux\b", r"\bunix\b"],
    "Agile": [r"\bagile\b", r"\bscrum\b"],
    "Figma": [r"\bfigma\b"],
    "Snowflake": [r"\bsnowflake\b"],
    "Databricks": [r"\bdatabricks\b"],
    "dbt": [r"\bdbt\b"],
    "Airflow": [r"\bairflow\b", r"\bapache\s+airflow\b"],
}

COMPILED_SKILL_PATTERNS: Dict[str, list[re.Pattern[str]]] = {
    canonical: [re.compile(pat, re.IGNORECASE) for pat in patterns]
    for canonical, patterns in SKILL_CANONICAL_PATTERNS.items()
}


def clean_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def normalize_title(title: str) -> str:
    text = clean_whitespace(title).lower()
    text = re.sub(r"[^\w\s+#./-]", " ", text)
    tokens = []
    for tok in text.split():
        tokens.append(TITLE_ABBREVIATIONS.get(tok, tok))
    return clean_whitespace(" ".join(tokens))


def normalize_company(company: str) -> str:
    text = clean_whitespace(company).lower()
    text = COMPANY_LEGAL_SUFFIXES.sub("", text)
    text = re.sub(r"[^\w\s&]", " ", text)
    return clean_whitespace(text)


def normalize_location(location: str) -> str:
    text = clean_whitespace(location).lower()
    text = re.sub(r"[,/|]+", " ", text)
    text = clean_whitespace(text)
    for alias, canonical in LOCATION_ALIASES.items():
        text = re.sub(rf"\b{re.escape(alias)}\b", canonical, text)
    return clean_whitespace(text)


def canonicalize_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        query_pairs = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() not in TRACKING_QUERY_PARAMS and not k.lower().startswith("utm_")
        ]
        clean_path = parsed.path.rstrip("/")
        return urlunparse(
            (
                parsed.scheme.lower() or "https",
                parsed.netloc.lower(),
                clean_path,
                "",
                urlencode(sorted(query_pairs)),
                "",
            )
        )
    except Exception:
        return url.strip().lower()


def tokenize(text: str) -> Set[str]:
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return {tok for tok in cleaned.split() if len(tok) > 2}


def jaccard_similarity(text_a: str, text_b: str) -> float:
    tokens_a = tokenize(text_a)
    tokens_b = tokenize(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return intersection / union if union else 0.0


def normalize_skill_name(skill: str) -> str:
    cleaned = clean_whitespace(skill)
    if not cleaned:
        return ""
    for canonical, patterns in COMPILED_SKILL_PATTERNS.items():
        for pat in patterns:
            if pat.search(cleaned):
                return canonical
    return cleaned
