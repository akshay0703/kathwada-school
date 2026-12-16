"""
Approved school catalog for the AI assistant.

This is the ONLY source of subject lists the assistant may propose. It is
plain data, version-controlled, and meant to be edited by a person: change a
list here, bump CATALOG_VERSION, and the planner follows. The assistant never
invents subjects or combinations that are not listed below, and a missing
entry is reported to the Admin as a question rather than guessed.

Sources (supplied by the school):
- Std 9, Std 10 and Std 11-12 Commerce lists as given by the school.
- Std 11-12 Arts: NO approved list has been supplied yet, so Arts is a known
  stream that is deliberately "pending" (see STREAMS vs OFFERINGS).

Data-model note: there is no stream/medium field in the database. For now a
stream (Commerce, Arts) is represented as a Section label, so "Std 11
Commerce" means the class-section Std 11 / section "Commerce".

Medium and board are school-level display information only (SCHOOL).

The short subject `code` values are the assistant's proposed internal codes
(the Subject model requires a unique code); they are not curriculum content.
`aliases` exist only to RECOGNISE already-existing records under a different
spelling (so we do not create duplicates); they never add subjects.
"""

CATALOG_VERSION = "2026.1"

SCHOOL = {"board": "GSEB", "medium": "Gujarati"}

SUBJECTS = {
    "Gujarati": {"code": "GUJ"},
    "English": {"code": "ENG"},
    "Maths": {"code": "MATH", "aliases": ["Mathematics", "Math"]},
    "Science": {"code": "SCI"},
    "Social Science": {"code": "SS", "aliases": ["Social Studies"]},
    "Sanskrit": {"code": "SAN"},
    "Hindi": {"code": "HIN"},
    "Economics": {"code": "ECO"},
    "Statistics": {"code": "STAT"},
    "Accountancy": {"code": "ACC", "aliases": ["Accounting", "Accounts"]},
    "Business Administration": {"code": "BA"},
}

# Streams the school runs per class. Std 9-10 have none.
STREAMS = {
    "Std 11": ["Commerce", "Arts"],
    "Std 12": ["Commerce", "Arts"],
}

# What each class (and stream) offers. A stream listed in STREAMS but missing
# here (currently Arts) has no approved subject list yet.
OFFERINGS = [
    {
        "classes": ["Std 9"],
        "stream": None,
        "subjects": ["Gujarati", "English", "Maths", "Science", "Social Science"],
        # Supplied as "Sanskrit/Hindi": the Admin must say which one(s).
        "choose_from": [{"label": "Sanskrit/Hindi", "options": ["Sanskrit", "Hindi"]}],
    },
    {
        "classes": ["Std 10"],
        "stream": None,
        "subjects": ["Gujarati", "English", "Maths", "Science", "Sanskrit", "Social Science", "Hindi"],
    },
    {
        "classes": ["Std 11", "Std 12"],
        "stream": "Commerce",
        "subjects": ["Gujarati", "English", "Economics", "Statistics", "Accountancy", "Business Administration"],
    },
]


def _class_number(name):
    return int(name.split()[-1])


def class_names():
    names = {c for offering in OFFERINGS for c in offering["classes"]} | set(STREAMS)
    return sorted(names, key=_class_number)


def class_order(name):
    return _class_number(name)


def streams_for(class_name):
    return list(STREAMS.get(class_name, []))


def offering_for(class_name, stream):
    for offering in OFFERINGS:
        if class_name in offering["classes"] and offering.get("stream") == stream:
            return offering
    return None


def subject_spec(name):
    data = SUBJECTS[name]
    return {"name": name, "code": data["code"], "aliases": list(data.get("aliases", []))}


def validate_catalog():
    """Raise ValueError if the catalog is internally inconsistent (run by the tests)."""
    problems = []
    codes = {}
    seen_names = {}
    for name, data in SUBJECTS.items():
        if len(name) > 100:
            problems.append(f"subject name too long: {name}")
        code = data["code"]
        if not code or len(code) > 20:
            problems.append(f"bad code for {name}: {code!r}")
        if code.lower() in codes:
            problems.append(f"duplicate code {code} ({name} and {codes[code.lower()]})")
        codes[code.lower()] = name
        for label in [name, *data.get("aliases", [])]:
            key = " ".join(label.lower().split())
            if key in seen_names and seen_names[key] != name:
                problems.append(f"name/alias {label!r} is used by both {seen_names[key]} and {name}")
            seen_names[key] = name
    for offering in OFFERINGS:
        listed = list(offering["subjects"])
        for group in offering.get("choose_from", []):
            listed += group["options"]
        if len(listed) != len(set(listed)):
            problems.append(f"duplicate subject in offering {offering['classes']}/{offering['stream']}")
        for subject in listed:
            if subject not in SUBJECTS:
                problems.append(f"unknown subject {subject!r} in offering {offering['classes']}")
        for class_name in offering["classes"]:
            if not class_name.startswith("Std ") or not class_name.split()[-1].isdigit():
                problems.append(f"bad class name {class_name!r}")
            stream = offering.get("stream")
            if stream is not None and stream not in STREAMS.get(class_name, []):
                problems.append(f"{class_name} has an offering for undeclared stream {stream!r}")
            if stream is None and class_name in STREAMS:
                problems.append(f"{class_name} has streams but also a stream-less offering")
    if problems:
        raise ValueError("; ".join(problems))
