"""Audit details in plain English (decision 052).

The audit log stores what changed as data (`before`/`after`), which is right for the
record and wrong for the people reading it: lab staff aren't programmers. This turns
one entry into short sentences, e.g. "Status: Collected → Received" or "Paid ₦1,500.00
by POS (card)". Internal ids, file names and fingerprints are left out; they mean
nothing to a reader and stay in the stored record.

Pure functions only: no database, so every sentence is easy to test.
"""

from collections.abc import Callable, Mapping
from datetime import date, datetime
from typing import Any, Final
from zoneinfo import ZoneInfo

# Never shown: internal references and storage details.
HIDDEN: Final = frozenset(
    {
        "barcode",
        "sha256",
        "logo_key",
        "background_key",
        "bytes",
        "link_id",
        "alert_id",
        "report_id",
        "versions",
    }
)

FIELD_LABELS: Final[dict[str, str]] = {
    # samples and results
    "status": "Status",
    "collected_at": "Collected at",
    "due_at": "Due by",
    "reason": "Reason",
    "recollection": "New sample to collect",
    "note": "Note",
    "comment": "Note",
    "tests": "Tests",
    "criticals": "Critical values",
    "parameter": "Result",
    # requests and payments
    "lab_no": "Lab number",
    "priority": "Priority",
    "amount_kobo": "Amount",
    "price_kobo": "Price",
    "method": "Paid by",
    "from": "Payment was",
    "labels": "Labels printed",
    # people
    "full_name": "Name",
    "email": "Email",
    "roles": "Roles",
    "sections": "Sections",
    "surname": "Surname",
    "first_name": "First name",
    "other_names": "Other names",
    "sex": "Sex",
    "date_of_birth": "Date of birth",
    "dob_estimated": "Birth date estimated",
    "phone": "Phone",
    "hospital_no": "Hospital number",
    "address": "Address",
    "confirmed_not_duplicate": "Confirmed not a duplicate",
    "facility": "Hospital or clinic",
    # catalogue
    "code": "Code",
    "name": "Name",
    "type": "Kind of result",
    "fields": "Results recorded",
    "section": "Section",
    "added": "Tests added",
    "container": "Container",
    "unit": "Unit",
    "decimals": "Decimal places",
    "tat_minutes": "Turnaround (minutes)",
    "active": "In use",
    # lab settings
    "legal_name": "Registered name",
    "escalation_minutes": "Critical alert moves on after (minutes)",
    "link_expiry_hours": "Patient links last (hours)",
    "signatories": "Report signatories",
    # the landing page (decision 055)
    "template": "Layout",
    "statement": "Statement",
    "about": "About the lab",
    "mission": "Mission",
    "vision": "Vision",
    # microbiology lists (decision 056)
    "gram": "Gram reaction",
    "drug_class": "Class",
    "antibiotics": "Antibiotics",
    "test": "Test",
    "period_from": "From",
    "period_to": "To",
    "samples": "Samples in it",
    "stage": "Stage reached",
    # alerts, links, reports, sign-in
    "level": "Level",
    "how": "How it was handled",
    "expires_at": "Expires",
    "replaced": "Older links cancelled",
    "failed_attempts": "Wrong tries so far",
    "version": "Version",
    "kind": "Kind",
    "recovery_codes": "Recovery codes made",
    "recovery_codes_left": "Recovery codes left",
    "sessions_ended": "Devices signed out",
    "other_sessions_ended": "Other devices signed out",
    "ended": "Devices signed out",
    "count": "How many",
    "manager_email": "Manager's email",
    "slug": "Address",
}

VALUE_LABELS: Final[dict[str, dict[str, str]]] = {
    "status": {
        "awaiting_collection": "Awaiting collection",
        "collected": "Collected",
        "received": "Received",
        "rejected": "Rejected",
        "in_progress": "In progress",
        "resulted": "Results entered",
        "sent_back": "Sent back",
        "released": "Released",
    },
    "reason": {
        "haemolysed": "Haemolysed",
        "clotted": "Clotted",
        "insufficient": "Insufficient volume",
        "wrong_container": "Wrong container",
        "unlabelled": "Unlabelled or mislabelled",
        "other": "Other",
    },
    "priority": {"routine": "Routine", "stat": "STAT"},
    "method": {"cash": "Cash", "transfer": "Bank transfer", "pos": "POS (card)"},
    "from": {"awaiting": "Awaiting payment", "pay_later": "Pay later", "paid": "Paid"},
    "roles": {
        "manager": "Manager",
        "chief_scientist": "Chief Scientist",
        "lab_scientist": "Lab Scientist",
        "front_desk": "Front Desk",
    },
    "sections": {
        "chem_path": "Chemical Pathology",
        "haematology": "Haematology",
        "microbiology": "Medical Microbiology",
    },
    "sex": {"M": "Male", "F": "Female", "male": "Male", "female": "Female", "any": "Any"},
    "type": {"numeric": "Number", "text": "Text", "choice": "Choice from a list"},
    "kind": {
        "preliminary": "Preliminary",
        "final": "Final",
        "amended": "Amended",
        "summary": "Summary",
        "detailed": "Detailed (with patients)",
    },
    "template": {"classic": "Classic", "split": "Split", "simple": "Simple"},
    "gram": {"pos": "Gram-positive", "neg": "Gram-negative", "n/a": "Not Gram-stained"},
    "stage": {
        "microscopy": "Microscopy",
        "culture": "Culture read",
        "identification": "Organism identified",
        "sensitivity": "Sensitivities read",
    },
    "level": {
        "1": "1, the requesting doctor",
        "2": "2, the section's Chief Scientists",
        "3": "3, the Manager",
    },
}
VALUE_LABELS["section"] = VALUE_LABELS["sections"]

MONEY: Final = frozenset({"amount_kobo", "price_kobo"})
MOMENTS: Final = frozenset({"collected_at", "due_at", "expires_at"})
DAYS: Final = frozenset({"date_of_birth"})


def describe(
    action: str,
    before: Mapping[str, Any] | None,
    after: Mapping[str, Any] | None,
    zone: ZoneInfo,
) -> list[str]:
    """Plain sentences for one entry. `before` is None when the reader may not see it
    (a Chief Scientist) or when nothing came before (a new record)."""
    special = _SPECIAL.get(action)
    if special is not None:
        return special(before or {}, after or {}, zone)
    return _changes(before or {}, after or {}, zone)


# ── The general rule: "Label: old → new", or "Label: value" ──────────────
def _changes(before: Mapping[str, Any], after: Mapping[str, Any], zone: ZoneInfo) -> list[str]:
    lines: list[str] = []
    for key in _keys(before, after):
        if key in HIDDEN or key == "id" or key.endswith("_id"):
            continue
        label = FIELD_LABELS.get(key, key.replace("_", " ").capitalize())
        new = _value(key, after.get(key), zone) if key in after else None
        if key in before:
            old = _value(key, before[key], zone)
            lines.append(f"{label}: {old} → {new}" if key in after else f"{label} was {old}")
        else:
            lines.append(f"{label}: {new}")
    return lines


def _keys(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    seen = list(before)
    return seen + [k for k in after if k not in before]


def _value(key: str, value: Any, zone: ZoneInfo) -> str:
    if value is None or value == "" or value == []:
        return "not set"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if key in MONEY and isinstance(value, int | float | str):
        return naira(int(value))
    if key in MOMENTS and isinstance(value, str):
        return _moment(value, zone)
    if key in DAYS and isinstance(value, str):
        return _day(value)
    if key == "signatories" and isinstance(value, list):
        return "; ".join(_signatory(s) for s in value) or "none"
    labels = VALUE_LABELS.get(key, {})
    if isinstance(value, list):
        return ", ".join(labels.get(str(v), _plain(v)) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{k} {_plain(v)}" for k, v in value.items())
    return labels.get(str(value), _plain(value))


def _plain(value: Any) -> str:
    if isinstance(value, float):
        return trim(str(value))
    if isinstance(value, str) and value.replace(".", "", 1).isdigit():
        return trim(value)
    return str(value)


def _signatory(item: Any) -> str:
    if isinstance(item, dict):
        name, title = item.get("name", ""), item.get("title", "")
        return f"{name}, {title}" if title else str(name)
    return str(item)


def naira(kobo: int) -> str:
    """Integer kobo as naira, e.g. 150000 → "₦1,500.00" (money is never a float)."""
    sign = "-" if kobo < 0 else ""
    whole, part = divmod(abs(kobo), 100)
    return f"{sign}₦{whole:,}.{part:02d}"


def trim(number: str) -> str:
    """ "1.9000" → "1.9", "5.0" → "5", "100" → "100": stored values carry padding."""
    if "." not in number:
        return number
    return number.rstrip("0").rstrip(".")


def _moment(iso: str, zone: ZoneInfo) -> str:
    """A stored UTC moment in the lab's own time, e.g. "10 Dec 2026, 06:29"."""
    try:
        local = datetime.fromisoformat(iso).astimezone(zone)
    except ValueError:
        return iso
    return f"{local.day} {local:%b %Y, %H:%M}"


def _day(iso: str) -> str:
    try:
        day = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{day.day} {day:%b %Y}"


# ── Entries that read better as sentences of their own ───────────────────
def _results(_before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    """result.entered / result.amended: each test's values, flags and what they replaced."""
    lines: list[str] = []
    for test in after.get("tests") or []:
        if not isinstance(test, dict):
            lines.append(f"Test: {test}")
            continue
        replaced = test.get("replaced") or {}
        parts = []
        for code, entry in (test.get("values") or {}).items():
            value = entry.get("value") if isinstance(entry, dict) else entry
            flag = entry.get("flag") if isinstance(entry, dict) else None
            text = f"{code} {_plain(value)}" + (f" {flag}" if flag else "")
            if code in replaced:
                text += f" (was {_plain(replaced[code])})"
            parts.append(text)
        version = test.get("version")
        name = str(test.get("test"))
        if isinstance(version, int) and version > 1:
            name += f" (version {version})"
        lines.append(f"{name}: {'; '.join(parts) or 'no values'}")
    if after.get("criticals"):
        lines.append("Critical values: " + ", ".join(_critical(c) for c in after["criticals"]))
    if after.get("reason"):
        lines.append(f"Reason: {after['reason']}")
    return lines


def _released(_before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    lines = [f"Tests: {', '.join(map(str, after.get('tests') or []))}"]
    versions = after.get("versions") or {}
    amended = {t: v for t, v in versions.items() if isinstance(v, int) and v > 1}
    if amended:
        lines.append("Amended: " + ", ".join(f"{t} (version {v})" for t, v in amended.items()))
    if after.get("criticals"):
        lines.append("Critical values: " + ", ".join(_critical(c) for c in after["criticals"]))
    return lines


def _critical(code: Any) -> str:
    return str(code).replace(".", " ")


def _paid(_before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    amount = naira(int(after.get("amount_kobo") or 0))
    method = VALUE_LABELS["method"].get(str(after.get("method")), str(after.get("method")))
    line = f"Paid {amount} by {method}"
    was = VALUE_LABELS["from"].get(str(after.get("from")))
    return [line + (f" (was {was.lower()})" if was else "")]


def _ranges(before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    lines: list[str] = []
    if "ranges" in before:
        lines += [f"Before: {_range(r)}" for r in before["ranges"]] or ["Before: no ranges"]
    lines += [f"Now: {_range(r)}" for r in after.get("ranges") or []] or ["Now: no ranges"]
    return lines


def _range(r: Mapping[str, Any]) -> str:
    sex = {"M": "Male", "F": "Female"}.get(str(r.get("sex")), "Any sex")
    text = f"{sex}, {_ages(r.get('age_min_days') or 0, r.get('age_max_days'))}: "
    low, high = r.get("low"), r.get("high")
    if low is not None and high is not None:
        text += f"{_plain(low)} to {_plain(high)}"
    elif low is not None:
        text += f"at least {_plain(low)}"
    elif high is not None:
        text += f"up to {_plain(high)}"
    else:
        text += "no limits"
    criticals = []
    if r.get("critical_low") is not None:
        criticals.append(f"below {_plain(r['critical_low'])}")
    if r.get("critical_high") is not None:
        criticals.append(f"above {_plain(r['critical_high'])}")
    if criticals:
        text += "; critical " + " or ".join(criticals)
    return text


def _ages(low: int, high: int | None) -> str:
    if low == 0 and high is None:
        return "all ages"
    if high is None:
        return f"{_age(low)} and over"
    if low == 0:
        return f"under {_age(high)}"
    return f"{_age(low)} to under {_age(high)}"


def _age(days: int) -> str:
    if days >= 365 and days % 365 < 5:
        years = days // 365
        return f"{years} year" + ("s" if years != 1 else "")
    if days >= 28:
        months = round(days / 30.44)
        return f"{months} month" + ("s" if months != 1 else "")
    return f"{days} day" + ("s" if days != 1 else "")


def _sign_in_failed(
    _before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo
) -> list[str]:
    return [f"Email tried: {after['email']}"] if after.get("email") else []


def _link(_before: Mapping[str, Any], after: Mapping[str, Any], zone: ZoneInfo) -> list[str]:
    lines = []
    if after.get("expires_at"):
        lines.append(f"Expires {_moment(str(after['expires_at']), zone)}")
    if after.get("replaced"):
        lines.append("The patient's older link stopped working")
    return lines


def _report(_before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    kind = VALUE_LABELS["kind"].get(str(after.get("kind")), "")
    version = after.get("version")
    label = " ".join(p for p in (kind, "report") if p).capitalize()
    return [f"{label}, version {version}"] if version else ([label] if kind else [])


def _lists_loaded(
    _before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo
) -> list[str]:
    return [
        f"{after.get('organisms', 0)} organisms, {after.get('antibiotics', 0)} antibiotics "
        f"and {after.get('panels', 0)} panels added"
    ]


def _registered(_before: Mapping[str, Any], after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    if after.get("confirmed_not_duplicate"):
        return ["A similar patient already existed; staff confirmed this is a different person"]
    return []


def _logo(_before: Mapping[str, Any], _after: Mapping[str, Any], _zone: ZoneInfo) -> list[str]:
    return []  # the action says it all; the file name means nothing to a reader


Describer = Callable[[Mapping[str, Any], Mapping[str, Any], ZoneInfo], list[str]]

_SPECIAL: Final[dict[str, Describer]] = {
    "result.entered": _results,
    "result.amended": _results,
    "result.released": _released,
    "request.paid": _paid,
    "catalogue.ranges_replaced": _ranges,
    "auth.sign_in_failed": _sign_in_failed,
    "result_link.created": _link,
    "report.generated": _report,
    "report.opened": _report,
    "patient.registered": _registered,
    "micro.lists_loaded": _lists_loaded,
    "lab.logo_changed": _logo,
    "lab.logo_removed": _logo,
    "lab.background_changed": _logo,
    "lab.background_removed": _logo,
}
