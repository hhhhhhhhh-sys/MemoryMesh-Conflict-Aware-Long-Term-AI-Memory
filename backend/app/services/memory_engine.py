import re
from dataclasses import dataclass


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "company", "currently",
    "does", "for", "from", "has", "in", "is", "it", "our", "the", "their",
    "to", "use", "used", "uses", "we", "with",
}


@dataclass(frozen=True)
class Fact:
    information: str
    category: str
    entity: str
    predicate: str
    value: str
    context: str = ""


def _category(text: str) -> str:
    lower = text.lower()
    if any(term in lower for term in ("mysql", "postgres", "database", "mongodb", "python", "typescript", "version")):
        return "Technology"
    if any(term in lower for term in ("employee", "department", "manager", "role", "works in")):
        return "People"
    if any(term in lower for term in ("project", "status", "deadline", "completed")):
        return "Projects"
    if any(term in lower for term in ("policy", "prefers", "likes", "preference")):
        return "Preferences"
    return "General"


def _predicate_value(text: str) -> tuple[str, str]:
    lower = text.lower()
    patterns = [
        ("database", r"\b(mysql|postgresql|postgres|mongodb|sqlite|oracle)\b"),
        ("employee_count", r"\b(\d+)\s+(?:employees|people|staff)\b"),
        ("department", r"\b(?:department|works in)\s+(?:is\s+)?([a-z][a-z -]+)"),
        ("department", r"\b(?:moved|transferred)\s+(?:from\s+[^.]+?\s+to\s+|to\s+)([a-z][a-z -]+)"),
        ("project_status", r"\b(?:project\s+\w+\s+(?:is\s+)?|status\s+(?:is\s+)?)(planned|active|blocked|completed|on hold|cancelled)\b"),
        ("software_version", r"\b(?:version\s+|v)(\d+(?:\.\d+){0,3})\b"),
    ]
    for predicate, pattern in patterns:
        matches = list(re.finditer(pattern, lower))
        if matches:
            match = matches[-1] if predicate == "database" and re.search(r"\b(migrat|switch|move|chang)", lower) else matches[0]
            return predicate, match.group(1).strip()
    tokens = [word for word in re.findall(r"[a-z0-9+#.-]+", lower) if word not in STOP_WORDS]
    return ("general:" + " ".join(tokens[:-1]), tokens[-1] if tokens else lower)


def _entity(text: str) -> str:
    lower = text.lower()
    if any(word in lower for word in ("company", "organization", "we ", "our ")):
        return "company"
    match = re.search(r"\b(?:employee|person|user)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text)
    if match:
        return match.group(1).lower()
    names = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", text)
    for name in names:
        if name.casefold() not in {"the", "a", "an", "employee", "person", "user"}:
            return name.casefold()
    if "employee" in lower or "person" in lower or "user" in lower:
        return "employee"
    return " ".join(re.findall(r"[a-z0-9]+", text.lower())[:3]) or "general"


def _context(text: str) -> str:
    match = re.search(
        r"\b(?:during|while|at|in|for)\s+(?:the\s+)?(weekends?|weekdays?|summer|winter|office|home|work|production|staging|development|testing)\b",
        text, re.IGNORECASE,
    )
    return match.group(1).casefold() if match else ""


def rule_extract(text: str) -> list[Fact]:
    clauses = [part.strip(" ,.;") for part in re.split(r"\s+(?:and|also)\s+", text, flags=re.IGNORECASE) if part.strip(" ,.;")]
    facts = []
    for clause in clauses:
        predicate, value = _predicate_value(clause)
        facts.append(Fact(
            information=clause,
            category=_category(clause),
            entity=_entity(text),
            predicate=predicate,
            value=value,
            context=_context(clause),
        ))
    return facts


def classify_pair(existing: Fact, incoming: Fact) -> str | None:
    if existing.information.casefold().strip() == incoming.information.casefold().strip():
        return "duplicate"
    same_subject = existing.entity == incoming.entity and existing.predicate == incoming.predicate
    if not same_subject:
        return None
    if existing.value.casefold() == incoming.value.casefold():
        return "duplicate"
    if existing.context != incoming.context and (existing.context or incoming.context):
        return "context-dependent"
    if re.search(
        r"\b(?:migrat\w*|switch\w*|mov\w*|chang\w*|replac\w*|updat\w*)\b"
        r"|\bnow\s+(?:uses?|use|has|have)\b",
        incoming.information,
        re.IGNORECASE,
    ):
        return "updated"
    if existing.predicate == "department":
        return "updated"
    return "contradiction"
