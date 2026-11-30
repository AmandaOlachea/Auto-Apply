import hashlib
import io
import json
import re
import zipfile
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from docx import Document
from pypdf import PdfReader

PROFILE_FIELDS = (
    "name",
    "email",
    "phone",
    "location",
    "portfolio",
    "work_authorization",
    "sponsorship",
    "salary_expectation",
    "experience_level",
    "relocation",
)
FACT_TYPES = (
    "background",
    "employment",
    "education",
    "certification",
    "skill",
    "project",
    "publication",
    "portfolio",
)
DEFAULT_PREFS = {
    "titles": [],
    "industries": [],
    "locations": [],
    "workplaces": [],
    "salary_min": 0,
    "excluded_employers": [],
    "excluded_categories": [],
    "employment_types": [],
    "experience_levels": [],
    "relocate": False,
    "max_age_days": 0,
    "weights": {
        "skills": 35,
        "role": 25,
        "location": 15,
        "salary": 10,
        "experience": 10,
        "education": 5,
    },
    "threshold": 70,
}
DEFAULT_OPTIONS = {
    "mode": "assisted",
    "daily_limit": 5,
    "automatic_opt_in": False,
    "retention_days": 30,
    "notification_channel": "off",
    "live": False,
    "auto_queue": False,
}
LIMIT = 5 * 1024 * 1024


def pack(value):
    return json.dumps(value, ensure_ascii=False).encode()


def unpack(value):
    return json.loads(value)


def parse_resume(filename, data):
    if not data or len(data) > LIMIT:
        raise ValueError("Choose a PDF or DOCX of up to 5 MiB.")
    ext = Path(filename).suffix.lower()
    if ext == ".pdf" and data.startswith(b"%PDF-"):
        pdf = PdfReader(io.BytesIO(data), strict=False)
        if pdf.is_encrypted or len(pdf.pages) > 60:
            raise ValueError("Choose an unlocked PDF with at most 60 pages.")
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        blocks = text.splitlines()
    elif ext == ".docx" and zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if (
                len(entries) > 800
                or sum(x.file_size for x in entries) > 24 * 1024 * 1024
                or any(
                    "vbaProject" in x.filename
                    or "/embeddings/" in x.filename
                    or ".." in x.filename
                    for x in entries
                )
            ):
                raise ValueError("Unsupported document contents.")
        doc = Document(io.BytesIO(data))
        blocks = [p.text for p in doc.paragraphs] + [
            c.text for t in doc.tables for row in t.rows for c in row.cells
        ]
        text = "\n".join(blocks)
    else:
        raise ValueError("File contents must match a PDF or DOCX extension.")
    if len(text) > 250000 or not text.strip():
        raise ValueError("Choose a text-based résumé under 250,000 characters.")
    headings = {
        "education": "education",
        "academic qualifications": "education",
        "employment": "employment",
        "experience": "employment",
        "work experience": "employment",
        "professional experience": "employment",
        "employment history": "employment",
        "projects": "project",
        "project": "project",
        "capstone projects": "project",
        "publications": "publication",
        "publication": "publication",
        "skills": "skill",
        "skill": "skill",
        "technical skills": "skill",
        "certification": "certification",
        "certifications": "certification",
        "certificates": "certification",
        "portfolio": "portfolio",
        "research interests": "background",
        "conferences and presentations": "background",
        "leadership and service during undergraduate": "background",
        "honors and awards": "background",
        "awards": "background",
        "honor societies": "background",
        "scholarships": "background",
        "summary": "background",
        "professional summary": "background",
    }
    items = []
    kind = None
    label = ""
    grouped = False
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            if kind == "employment":
                grouped = False
            continue
        if (
            kind == "employment"
            and len(lines) > 1
            and re.search(r"\b(?:19|20)\d{2}\b", lines[1])
        ):
            items.append({"kind": kind, "text": "\n".join(lines)[:2000]})
            grouped = True
            continue
        for line in lines:
            header, sep, body = line.partition(":")
            key = header.strip().casefold()
            if key in headings:
                kind = headings[key]
                label = header.strip() if kind == "background" else ""
                grouped = False
                if not body.strip():
                    continue
                line = body.strip()
            elif (
                kind == "skill"
                and sep
                and key
                in {
                    "programming languages",
                    "languages",
                    "databases",
                    "software",
                    "tools",
                    "frameworks",
                    "platforms",
                    "technologies",
                }
            ):
                line = body.strip()
            elif kind == "project" and line.endswith(":"):
                items.append({"kind": kind, "text": line})
                grouped = True
                continue
            elif grouped and kind in {"project", "employment"}:
                previous = items[-1]["text"]
                if len(previous) + len(line) < 2000:
                    items[-1]["text"] = previous + "\n" + line
                    continue
            if kind is None:
                continue
            entries = (
                re.split(r"[,;](?![^()]*\))", line)
                if kind in {"skill", "certification"}
                else [line]
            )
            for entry in entries:
                if entry.strip():
                    value = (label + ": " if label else "") + entry.strip()
                    items.append({"kind": kind, "text": value[:2000]})
    return text, items[:250]


def docx_bytes(title, paragraphs):
    doc = Document()
    doc.add_heading(title, 0)
    for line in paragraphs:
        if line:
            doc.add_paragraph(str(line))
    output = io.BytesIO()
    doc.save(output)
    return output.getvalue()


def normalize(raw, source):
    title = str(raw.get("title", "")).strip()
    org = str(raw.get("employer", "")).strip()
    if not title or not org:
        raise ValueError("Every job needs a title and employer.")
    url = str(raw.get("url") or "").strip()
    if url:
        parts = urlsplit(url)
        if (
            parts.scheme not in ("https", "http")
            or not parts.hostname
            or parts.username
            or parts.password
        ):
            raise ValueError("Use an HTTP(S) job URL.")
        pairs = sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_")
            and k.lower()
            not in ("gh_src", "lever-source", "ref", "source", "fbclid", "gclid")
        )
        canonical = urlunsplit(
            (
                parts.scheme,
                parts.netloc.lower(),
                parts.path.rstrip("/"),
                urlencode(pairs),
                "",
            )
        )
    else:
        canonical = ""
    loc = str(raw.get("location") or "Unspecified")
    external_id = str(raw.get("external_id") or "")
    identity = canonical or (
        "|".join([source, org, external_id])
        if external_id
        else "|".join([org, title, loc])
    )

    def amount(name):
        value = raw.get(name)
        return max(0, int(float(value))) if value not in (None, "") else None

    details = {
        k: str(raw.get(k) or "")[:1500]
        for k in (
            "experience",
            "education",
            "employment_type",
            "authorization",
            "posted",
            "preferred",
            "scenario",
        )
    }
    details.update(
        salary_min=amount("salary_min"),
        salary_max=amount("salary_max"),
        currency=raw.get("currency") or "USD",
        period=raw.get("period") or "year",
        skills=[
            s.strip() for s in str(raw.get("skills") or "").split(",") if s.strip()
        ],
    )
    return dict(
        identity=hashlib.sha256(identity.casefold().encode()).hexdigest(),
        title=title[:300],
        employer=org[:300],
        location=loc[:300],
        workplace=str(raw.get("workplace") or "unknown").lower(),
        category=str(raw.get("category") or "Other"),
        description=str(raw.get("description") or "")[:64000],
        source=source,
        url=url,
        external_id=external_id,
        details=details,
        expired=bool(raw.get("expired") in (True, "true", "1")),
    )


def match(job, profile, facts, criteria):
    cfg = {**DEFAULT_PREFS, **criteria}
    d = job["details"]
    text = (job["title"] + " " + job["description"]).casefold()
    skillset = {
        f["text"].casefold() for f in facts if f["kind"] == "skill" and f["verified"]
    }
    needed = list(d["skills"])
    if not needed:
        vocabulary = (
            "Python",
            "SQL",
            "PostgreSQL",
            "TypeScript",
            "Research",
            "JavaScript",
            "React",
            "Java",
            "Go",
            "Kubernetes",
            "Figma",
            "Tableau",
            "Docker",
            "Power BI",
            "Excel",
        )
        needed = [
            s
            for s in vocabulary
            if re.search(
                r"(?<!\w)" + re.escape(s) + r"(?!\w)", job["description"], re.I
            )
        ]
    found = [s for s in needed if s.casefold() in skillset]
    missing = [s for s in needed if s not in found]
    if not needed:
        found = sorted(s for s in skillset if s in text)

    def compare(options, value):
        return (
            None
            if not options or not value or value in ("unknown", "Unspecified")
            else float(any(str(x).casefold() in value.casefold() for x in options))
        )

    workplace = compare(cfg["workplaces"], job["workplace"])
    geo = compare(cfg["locations"], job["location"])
    location = [v for v in (workplace, geo) if v is not None]
    education = [f["text"] for f in facts if f["kind"] == "education" and f["verified"]]
    upper = d.get("salary_max")
    parts = dict(
        skills=len(found) / len(needed) if needed else (1.0 if found else None),
        role=compare(cfg["titles"], job["title"]),
        location=min(location) if location else None,
        salary=float(upper >= cfg["salary_min"])
        if cfg["salary_min"]
        and upper
        and d["currency"] == "USD"
        and d["period"] == "year"
        else None,
        experience=compare([profile["experience_level"]], d["experience"])
        if profile.get("experience_level")
        else None,
        education=compare([d["education"]], " ".join(education))
        if d["education"]
        else None,
    )
    blocks = []
    if job["expired"]:
        blocks.append("Posting has expired")
    if job["employer"].casefold() in [s.casefold() for s in cfg["excluded_employers"]]:
        blocks.append("Excluded employer")
    if any(
        s.casefold() in (job["title"] + " " + job["category"]).casefold()
        for s in cfg["excluded_categories"]
    ):
        blocks.append("Excluded category")
    if (
        d["authorization"]
        and d["authorization"].casefold()
        != profile.get("work_authorization", "").casefold()
    ):
        blocks.append("Verify work authorization")
    for name, value in (
        ("industries", job["category"]),
        ("employment_types", d["employment_type"]),
        ("experience_levels", d["experience"]),
    ):
        if cfg.get(name) and value and compare(cfg[name], value) == 0:
            blocks.append("Outside preferred " + name.replace("_", " "))
    if cfg.get("max_age_days") and d["posted"]:
        try:
            if (date.today() - date.fromisoformat(d["posted"][:10])).days > cfg[
                "max_age_days"
            ]:
                blocks.append("Posting exceeds preferred age")
        except ValueError:
            pass
    if not cfg.get("relocate") and re.search(
        r"relocation (?:is )?required|must relocate", text
    ):
        blocks.append("Relocation required")
    questions = []
    for label, preferences, evidence in (
        ("role", cfg["titles"], parts["role"]),
        ("work arrangement", cfg["workplaces"], workplace),
        ("location", cfg["locations"], geo),
    ):
        if preferences and evidence != 1:
            questions.append(
                "Review the " + label + " against your search preferences."
            )
    if cfg["salary_min"] and parts["salary"] is None:
        questions.append("Pay is missing or uses a different currency or period.")
    if parts["salary"] == 0:
        blocks.append("Salary below the requested minimum")
    weights = {**DEFAULT_PREFS["weights"], **cfg.get("weights", {})}
    known = sum(weights[k] for k, v in parts.items() if v is not None)
    score = (
        round(
            100 * sum(weights[k] * v for k, v in parts.items() if v is not None) / known
        )
        if known
        else 0
    )
    confidence = round(100 * known / max(1, sum(weights.values())))
    return {
        "score": score,
        "breakdown": parts,
        "matching": found,
        "missing": missing,
        "disqualifiers": blocks,
        "confidence": confidence,
        "questions": questions,
        "recommendation": "skip"
        if blocks
        else (
            "apply"
            if score >= cfg["threshold"] and confidence >= 40 and not questions
            else "review"
        ),
        "explanation": f"{known} weighted points have comparable evidence. Unknown requirements are excluded from the score.",
        "preferred": d.get("preferred", ""),
    }


def interpret(text):
    t = text.lower()
    result = {**DEFAULT_PREFS}
    result["workplaces"] = [x for x in ["remote", "hybrid", "onsite"] if x in t]
    amount = re.search(r"\$\s*([\d,]+)\s*(k?)", t)
    if amount:
        result["salary_min"] = int(amount[1].replace(",", "")) * (
            1000 if amount[2] else 1
        )
    role = re.split(
        r"\b(?:paying|salary|earning|exclude|at least|with a minimum)\b", t
    )[0]
    role = re.sub(
        r"\b(find|me|remote|hybrid|onsite|or|and|positions?|jobs?|roles?)\b",
        lambda m: "," if m[0] in ("or", "and") else "",
        role,
    )
    result["titles"] = [s.strip(" .") for s in role.split(",") if s.strip(" .")]
    if "exclude" in t:
        result["excluded_categories"] = [
            s.strip(" .")
            for s in re.split(r",|\band\b", t.split("exclude", 1)[1])
            if s.strip(" .")
        ]
    return result
