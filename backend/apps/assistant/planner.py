"""
Stage 2.2 - the READ-ONLY planner.

plan(intent) turns a small structured request into a preview of the changes it
would need, by comparing the request and the approved catalog (catalog.py)
against what already exists in the database, including soft-deleted rows
(their unique names/codes are still reserved by the database).

Hard guarantees:
- It never writes. It only reads (SELECTs) and builds a plain dict.
- It only knows three actions on classes, sections and subjects.
- Subjects come only from the approved catalog; free-form subject names from
  the request are never used.
- Every result is marked preview=True. Applying anything is a later, separate
  step that requires explicit Admin confirmation.

Possible results: "proposal" (each change is create / exists / conflict; a
conflict blocks the proposal), "clarification" (information is missing), or
"unsupported".
"""

import re
from collections import Counter

from apps.academics.models import (
    AcademicYear,
    ClassSection,
    ClassSectionSubject,
    SchoolClass,
    Section,
    Subject,
)
from apps.assistant import catalog
from apps.assistant.contract import STATUS_CLARIFICATION, STATUS_PROPOSAL, STATUS_UNSUPPORTED

NOTICE = "Preview only. No changes have been made."

_CLASS_RE = re.compile(r"^(?:std|standard)?\s*[.\-]?\s*(\d{1,2})$", re.IGNORECASE)
_SECTION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]{0,19}$")  # Section.name max_length is 20


class _BadIntent(Exception):
    pass


# ----------------------------------------------------------------- envelopes
def _envelope(status, **fields):
    return {
        "status": status,
        "preview": True,
        "notice": NOTICE,
        "school": dict(catalog.SCHOOL),
        "catalog_version": catalog.CATALOG_VERSION,
        **fields,
    }


def _clarify(question, missing, options=None, reason="missing_information"):
    return _envelope(
        STATUS_CLARIFICATION, question=question, missing=list(missing), options=list(options or []), reason=reason
    )


def _unsupported(reason):
    return _envelope(STATUS_UNSUPPORTED, reason=reason, supported_actions=sorted(_HANDLERS))


def _change(kind, action, label, **extra):
    return {"kind": kind, "action": action, "label": label, **extra}


def _proposal(action, target, summary, changes, warnings=None):
    counts = Counter(change["action"] for change in changes)
    normalised = {key: counts.get(key, 0) for key in ("create", "exists", "conflict")}
    return _envelope(
        STATUS_PROPOSAL,
        action=action,
        target=target,
        summary=summary,
        changes=changes,
        counts=normalised,
        blocked=normalised["conflict"] > 0,
        warnings=warnings or [],
    )


# ------------------------------------------------------------------- parsing
def _norm(value):
    return " ".join(str(value).lower().split())


def _text(intent, key):
    value = intent.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _BadIntent(f"'{key}' must be text.")
    value = " ".join(value.split())
    return value or None


def _parse_class_name(raw):
    match = _CLASS_RE.match(raw)
    if not match:
        return None
    name = f"Std {int(match.group(1))}"
    return name if name in catalog.class_names() else None


def _clean_section_name(raw):
    return raw if _SECTION_RE.match(raw) else None


# --------------------------------------------------------------- resolutions
def _resolve_named(records, name, noun):
    matches = [r for r in records if _norm(r.name) == _norm(name)]
    active = [r for r in matches if r.deleted_at is None]
    if len(active) == 1:
        return "exists", active[0]
    if len(active) > 1:
        return "conflict", f"More than one existing {noun} matches '{name}'."
    if matches:
        return "conflict", (
            f"A deleted {noun} named '{matches[0].name}' already exists. Its name is still reserved, "
            f"so it must be restored instead of created again."
        )
    return "create", None


def _resolve_subject(spec, subjects):
    names = {_norm(spec["name"]), *(_norm(a) for a in spec["aliases"])}
    matches = [s for s in subjects if _norm(s.name) in names]
    active = [s for s in matches if s.deleted_at is None]
    if len(active) == 1:
        return "exists", active[0]
    if len(active) > 1:
        return "conflict", f"More than one existing subject matches '{spec['name']}': " + ", ".join(s.name for s in active) + "."
    if matches:
        return "conflict", (
            f"A deleted subject named '{matches[0].name}' already exists. Its name and code are still "
            f"reserved, so it must be restored instead of created again."
        )
    clash = [s for s in subjects if s.code.lower() == spec["code"].lower()]
    if clash:
        return "conflict", f"The code '{spec['code']}' is already used by the subject '{clash[0].name}'."
    return "create", None


def _simple_change(kind, state, value, label, **extra):
    if state == "exists":
        return _change(kind, "exists", label, **extra)
    if state == "conflict":
        return _change(kind, "conflict", label, reason=value)
    return _change(kind, "create", label, **extra)


def _resolve_year(intent):
    """Return (year, None) or (None, clarification)."""
    years = list(AcademicYear.objects.order_by("-start_date"))
    wanted = _text(intent, "academic_year")
    labels = [y.label for y in years]
    if wanted:
        matches = [y for y in years if _norm(y.label) == _norm(wanted)]
        if len(matches) == 1:
            return matches[0], None
        return None, _clarify(
            f"I could not find the academic year '{wanted}'. Which academic year should be used?",
            ["academic_year"],
            labels,
        )
    current = [y for y in years if y.is_current]
    if len(current) == 1:
        return current[0], None
    return None, _clarify(
        "No single current academic year is set. Which academic year should be used?", ["academic_year"], labels
    )


# ------------------------------------------------------------------ handlers
def _plan_add_class(intent):
    raw = _text(intent, "class_name")
    if raw is None:
        return _clarify("Which class should be added?", ["class_name"], catalog.class_names())
    name = _parse_class_name(raw)
    if name is None:
        return _unsupported(f"'{raw}' is not a configured class. Configured classes: {', '.join(catalog.class_names())}.")
    state, value = _resolve_named(SchoolClass.all_with_deleted.all(), name, "class")
    change = _simple_change("class", state, value, name, order=catalog.class_order(name))
    summary = {
        "create": f"Create the class {name}.",
        "exists": f"{name} already exists. Nothing to create.",
        "conflict": f"{name} cannot be created because of a conflict.",
    }[state]
    return _proposal("add_class", {"class": name}, summary, [change])


def _plan_add_section(intent):
    raw = _text(intent, "section_name")
    if raw is None:
        return _clarify("What should the section be called?", ["section_name"])
    name = _clean_section_name(raw)
    if name is None:
        return _clarify(
            "Section names can use letters, numbers, spaces and hyphens, up to 20 characters. What should it be called?",
            ["section_name"],
            reason="invalid_value",
        )
    state, value = _resolve_named(Section.all_with_deleted.all(), name, "section")
    change = _simple_change("section", state, value, name)
    summary = {
        "create": f"Create the section {name}.",
        "exists": f"The section {name} already exists. Nothing to create.",
        "conflict": f"The section {name} cannot be created because of a conflict.",
    }[state]
    return _proposal("add_section", {"section": name}, summary, [change])


def _choose_groups(offering, intent):
    """Return (extra_subject_names, clarification_or_None) for 'choose one' groups."""
    groups = offering.get("choose_from", [])
    if not groups:
        return [], None
    raw = intent.get("choices")
    if raw is not None and (not isinstance(raw, list) or not all(isinstance(x, str) for x in raw) or len(raw) > 10):
        raise _BadIntent("'choices' must be a list of text values.")
    chosen_norm = {_norm(x) for x in (raw or [])}
    extra = []
    for group in groups:
        options = group["options"]
        picked = [o for o in options if _norm(o) in chosen_norm]
        unknown = chosen_norm - {_norm(o) for o in options}
        if not picked or unknown:
            return [], _clarify(
                f"This class offers {group['label']}. Which should be added?",
                ["choices"],
                options,
                reason="choice_required" if not unknown else "invalid_value",
            )
        extra += picked
    return extra, None


def _plan_class_subjects(intent):
    raw_class = _text(intent, "class_name")
    if raw_class is None:
        return _clarify("Which class are the subjects for?", ["class_name"], catalog.class_names())
    class_name = _parse_class_name(raw_class)
    if class_name is None:
        return _unsupported(f"'{raw_class}' is not a configured class. Configured classes: {', '.join(catalog.class_names())}.")

    track = _text(intent, "track")
    section_raw = _text(intent, "section")
    streams = catalog.streams_for(class_name)

    if streams:
        # Stream is represented as the section label (no stream field in the database).
        if track and section_raw and _norm(track) != _norm(section_raw):
            return _clarify(
                f"For {class_name} the stream is the section label. Did you mean {track} or {section_raw}?",
                ["track"],
                [track, section_raw],
                reason="conflicting_values",
            )
        pick = track or section_raw
        if pick is None:
            return _clarify(f"Which stream is this for: {' or '.join(streams)}?", ["track"], streams)
        stream = next((s for s in streams if _norm(s) == _norm(pick)), None)
        if stream is None:
            return _clarify(
                f"'{pick}' is not a stream of {class_name}. Which stream: {' or '.join(streams)}?",
                ["track"],
                streams,
                reason="invalid_value",
            )
        offering = catalog.offering_for(class_name, stream)
        if offering is None:
            return _clarify(
                f"No approved subject list has been supplied for {class_name} {stream} yet, so I cannot propose one. "
                f"Please provide the approved list so it can be added to the school catalog.",
                ["approved_subject_list"],
                reason="missing_catalog_entry",
            )
        section_name = stream
    else:
        if track:
            return _unsupported(f"{class_name} has no streams, so '{track}' does not apply.")
        offering = catalog.offering_for(class_name, None)
        if offering is None:  # defensive: class declared without any offering
            return _clarify(
                f"No approved subject list has been supplied for {class_name} yet.",
                ["approved_subject_list"],
                reason="missing_catalog_entry",
            )
        if section_raw is None:
            existing = sorted(s.name for s in Section.objects.all())
            return _clarify(f"Which section of {class_name} are the subjects for?", ["section"], existing)
        section_name = _clean_section_name(section_raw)
        if section_name is None:
            return _clarify(
                "Section names can use letters, numbers, spaces and hyphens, up to 20 characters. Which section?",
                ["section"],
                reason="invalid_value",
            )
        stream = None

    extra, clarification = _choose_groups(offering, intent)
    if clarification:
        return clarification

    year, clarification = _resolve_year(intent)
    if clarification:
        return clarification

    subject_names = list(offering["subjects"]) + extra
    specs = [catalog.subject_spec(n) for n in subject_names]

    # ---- read current state (soft-deleted rows included) ----
    classes = list(SchoolClass.all_with_deleted.all())
    sections = list(Section.all_with_deleted.all())
    subjects = list(Subject.all_with_deleted.all())

    changes = []
    class_state, class_value = _resolve_named(classes, class_name, "class")
    changes.append(_simple_change("class", class_state, class_value, class_name, order=catalog.class_order(class_name)))
    section_state, section_value = _resolve_named(sections, section_name, "section")
    changes.append(_simple_change("section", section_state, section_value, section_name))

    class_obj = class_value if class_state == "exists" else None
    section_obj = section_value if section_state == "exists" else None
    label = f"{class_name}-{section_name} ({year.label})"

    cs_state, cs_obj = "create", None
    if class_state == "conflict" or section_state == "conflict":
        cs_state = "blocked"
    elif class_obj and section_obj:
        matches = list(ClassSection.all_with_deleted.filter(school_class=class_obj, section=section_obj, academic_year=year))
        active = [m for m in matches if m.deleted_at is None]
        if active:
            cs_state, cs_obj = "exists", active[0]
        elif matches:
            cs_state = "conflict"
    if cs_state == "exists":
        changes.append(_change("class_section", "exists", label))
    elif cs_state == "conflict":
        changes.append(
            _change(
                "class_section",
                "conflict",
                label,
                reason="A deleted class-section for this class, section and year already exists. It must be restored instead of created again.",
            )
        )
    elif cs_state == "create":
        changes.append(_change("class_section", "create", label))

    resolved = []
    for spec in specs:
        state, value = _resolve_subject(spec, subjects)
        if state == "exists":
            note = f"Using the existing subject '{value.name}'." if _norm(value.name) != _norm(spec["name"]) else None
            changes.append(_change("subject", "exists", spec["name"], code=value.code, **({"note": note} if note else {})))
        elif state == "conflict":
            changes.append(_change("subject", "conflict", spec["name"], reason=value))
        else:
            changes.append(_change("subject", "create", spec["name"], code=spec["code"]))
        resolved.append((spec, state, value))

    warnings = []
    if cs_state in ("create", "exists"):
        linked_ids = set()
        if cs_obj is not None:
            links = ClassSectionSubject.objects.filter(class_section=cs_obj).select_related("subject")
            linked_ids = {link.subject_id for link in links}
            approved = {_norm(s["name"]) for s in specs} | {_norm(a) for s in specs for a in s["aliases"]}
            extra_names = sorted(link.subject.name for link in links if _norm(link.subject.name) not in approved)
            if extra_names:
                warnings.append(
                    "This class-section already has subjects outside the approved list: "
                    + ", ".join(extra_names)
                    + ". They would be left untouched."
                )
        for spec, state, value in resolved:
            if state == "conflict":
                continue
            already = state == "exists" and value.id in linked_ids
            changes.append(_change("class_section_subject", "exists" if already else "create", f"{label}: {spec['name']}"))

    counts = Counter(c["action"] for c in changes)
    summary = (
        f"{class_name} {stream or section_name} ({year.label}): "
        f"{counts.get('create', 0)} to create, {counts.get('exists', 0)} already exist"
        + (f", {counts.get('conflict', 0)} conflict(s) must be resolved first." if counts.get("conflict") else ".")
    )
    target = {"class": class_name, "section": section_name, "stream": stream, "academic_year": year.label}
    return _proposal("add_class_subjects", target, summary, changes, warnings)


_HANDLERS = {
    "add_class": _plan_add_class,
    "add_section": _plan_add_section,
    "add_class_subjects": _plan_class_subjects,
}


def plan(intent):
    """Build a read-only preview for a structured intent. Never writes."""
    if not isinstance(intent, dict):
        return _unsupported("The request could not be understood.")
    action = intent.get("action")
    handler = _HANDLERS.get(action) if isinstance(action, str) else None
    if handler is None:
        return _unsupported(
            "That action is not supported. I can only prepare previews for classes, sections and subjects."
        )
    try:
        return handler(intent)
    except _BadIntent as exc:
        return _unsupported(str(exc))
