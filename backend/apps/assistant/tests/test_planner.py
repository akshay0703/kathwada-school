import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.academics.models import (
    AcademicYear,
    ClassSection,
    ClassSectionSubject,
    SchoolClass,
    Section,
    Subject,
)
from apps.assistant import catalog
from apps.assistant.planner import plan

pytestmark = pytest.mark.django_db

COMMERCE = {"Gujarati", "English", "Economics", "Statistics", "Accountancy", "Business Administration"}


@pytest.fixture
def year():
    return AcademicYear.objects.create(label="2026-27", start_date="2026-06-01", end_date="2027-04-30", is_current=True)


def subjects_intent(**kw):
    return {"action": "add_class_subjects", **kw}


def commerce(**kw):
    return subjects_intent(class_name="Std 11", track="Commerce", **kw)


def labels(result, kind, action=None):
    return [c["label"] for c in result["changes"] if c["kind"] == kind and (action is None or c["action"] == action)]


def build_commerce_school(year, link=True):
    cls = SchoolClass.objects.create(name="Std 11", order=11)
    sec = Section.objects.create(name="Commerce")
    cs = ClassSection.objects.create(school_class=cls, section=sec, academic_year=year)
    made = {}
    for name in COMMERCE:
        subject = Subject.objects.create(name=name, code=catalog.subject_spec(name)["code"])
        made[name] = subject
        if link:
            ClassSectionSubject.objects.create(class_section=cs, subject=subject)
    return cls, sec, cs, made


# ------------------------------------------------------------ happy paths
def test_std11_commerce_on_an_empty_school_proposes_everything_as_a_preview(year):
    result = plan(commerce())

    assert result["status"] == "proposal"
    assert result["preview"] is True
    assert "No changes have been made" in result["notice"]
    assert result["blocked"] is False
    assert result["target"] == {"class": "Std 11", "section": "Commerce", "stream": "Commerce", "academic_year": "2026-27"}
    assert set(labels(result, "subject")) == COMMERCE
    # class + section + class-section + 6 subjects + 6 links, all new
    assert result["counts"] == {"create": 15, "exists": 0, "conflict": 0}
    assert result["school"] == {"board": "GSEB", "medium": "Gujarati"}


def test_subject_codes_in_the_preview_come_from_the_catalog(year):
    result = plan(commerce())

    codes = {c["label"]: c["code"] for c in result["changes"] if c["kind"] == "subject"}
    assert codes["Accountancy"] == "ACC" and codes["Statistics"] == "STAT"


def test_everything_already_exists(year):
    build_commerce_school(year)

    result = plan(commerce())

    assert result["counts"] == {"create": 0, "exists": 15, "conflict": 0}
    assert result["blocked"] is False


def test_partially_existing_school_only_proposes_the_missing_parts(year):
    cls, sec, cs, made = build_commerce_school(year, link=False)
    ClassSectionSubject.objects.create(class_section=cs, subject=made["English"])

    result = plan(commerce())

    assert labels(result, "class_section_subject", "exists") == ["Std 11-Commerce (2026-27): English"]
    assert len(labels(result, "class_section_subject", "create")) == 5
    assert result["counts"]["create"] == 5


def test_std12_commerce_uses_the_same_approved_list(year):
    result = plan(subjects_intent(class_name="Std 12", track="Commerce"))

    assert result["status"] == "proposal"
    assert set(labels(result, "subject")) == COMMERCE
    assert result["changes"][0] == {"kind": "class", "action": "create", "label": "Std 12", "order": 12}


@pytest.mark.parametrize("raw", ["Std 11", "std 11", "Std-11", "Std. 11", "Standard 11", "11", "  STD   11 "])
def test_class_names_are_normalised(year, raw):
    result = plan(subjects_intent(class_name=raw, track="Commerce"))

    assert result["status"] == "proposal"
    assert result["target"]["class"] == "Std 11"


def test_std10_with_a_section_uses_the_supplied_list(year):
    result = plan(subjects_intent(class_name="Std 10", section="A"))

    assert result["status"] == "proposal"
    assert set(labels(result, "subject")) == {
        "Gujarati", "English", "Maths", "Science", "Sanskrit", "Social Science", "Hindi",
    }
    assert result["target"]["stream"] is None and result["target"]["section"] == "A"


def test_std9_with_a_chosen_language_option(year):
    result = plan(subjects_intent(class_name="Std 9", section="A", choices=["hindi"]))

    assert result["status"] == "proposal"
    assert set(labels(result, "subject")) == {"Gujarati", "English", "Maths", "Science", "Social Science", "Hindi"}


def test_existing_subject_under_an_alias_is_reused_not_duplicated(year):
    cls = SchoolClass.objects.create(name="Std 10", order=10)
    sec = Section.objects.create(name="A")
    ClassSection.objects.create(school_class=cls, section=sec, academic_year=year)
    Subject.objects.create(name="Mathematics", code="MATH")

    result = plan(subjects_intent(class_name="Std 10", section="A"))

    maths = next(c for c in result["changes"] if c["kind"] == "subject" and c["label"] == "Maths")
    assert maths["action"] == "exists" and "Mathematics" in maths["note"]
    assert result["counts"]["conflict"] == 0


def test_section_label_matching_ignores_case(year):
    Section.objects.create(name="commerce")

    result = plan(commerce())

    assert labels(result, "section", "exists") == ["Commerce"]


def test_a_chosen_academic_year_overrides_the_current_one(year):
    AcademicYear.objects.create(label="2025-26", start_date="2025-06-01", end_date="2026-04-30")

    result = plan(commerce(academic_year="2025-26"))

    assert result["status"] == "proposal" and result["target"]["academic_year"] == "2025-26"


def test_subjects_outside_the_approved_list_are_reported_but_left_alone(year):
    cls, sec, cs, made = build_commerce_school(year)
    ClassSectionSubject.objects.create(class_section=cs, subject=Subject.objects.create(name="Chess Club", code="CHESS"))

    result = plan(commerce())

    assert any("Chess Club" in w for w in result["warnings"])
    assert "Chess Club" not in labels(result, "subject")


# ------------------------------------------------- conflicts (incl. soft-deleted)
def test_a_soft_deleted_subject_blocks_the_proposal(year):
    _, _, _, made = build_commerce_school(year, link=False)
    made["Statistics"].soft_delete()

    result = plan(commerce())

    assert result["blocked"] is True and result["counts"]["conflict"] == 1
    conflict = next(c for c in result["changes"] if c["action"] == "conflict")
    assert conflict["label"] == "Statistics" and "deleted" in conflict["reason"]
    assert all(not label.endswith(": Statistics") for label in labels(result, "class_section_subject"))


def test_a_code_used_by_a_different_subject_blocks_the_proposal(year):
    Subject.objects.create(name="Stats", code="STAT")

    result = plan(commerce())

    conflict = next(c for c in result["changes"] if c["action"] == "conflict")
    assert conflict["label"] == "Statistics" and "STAT" in conflict["reason"]
    assert result["blocked"] is True


def test_a_soft_deleted_class_blocks_the_proposal(year):
    SchoolClass.objects.create(name="Std 11", order=11).soft_delete()

    result = plan(commerce())

    assert result["blocked"] is True
    assert next(c for c in result["changes"] if c["kind"] == "class")["action"] == "conflict"
    assert labels(result, "class_section") == [] and labels(result, "class_section_subject") == []


def test_a_soft_deleted_section_blocks_the_proposal(year):
    Section.objects.create(name="Commerce").soft_delete()

    result = plan(commerce())

    assert result["blocked"] is True
    assert next(c for c in result["changes"] if c["kind"] == "section")["action"] == "conflict"


def test_a_soft_deleted_class_section_blocks_the_proposal(year):
    cls, sec, cs, _ = build_commerce_school(year, link=False)
    cs.soft_delete()

    result = plan(commerce())

    assert result["blocked"] is True
    assert next(c for c in result["changes"] if c["kind"] == "class_section")["action"] == "conflict"
    assert labels(result, "class_section_subject") == []


# ------------------------------------------------------------ clarification
def test_missing_class_asks_which_class(year):
    result = plan(subjects_intent())

    assert result["status"] == "clarification" and result["missing"] == ["class_name"]
    assert result["options"] == ["Std 9", "Std 10", "Std 11", "Std 12"]
    assert result["preview"] is True


def test_std11_without_a_stream_asks_for_it(year):
    result = plan(subjects_intent(class_name="Std 11"))

    assert result["status"] == "clarification" and result["missing"] == ["track"]
    assert result["options"] == ["Commerce", "Arts"]


@pytest.mark.parametrize("pick", ["Science", "A"])
def test_an_unknown_stream_asks_again(year, pick):
    result = plan(subjects_intent(class_name="Std 11", track=pick))

    assert result["status"] == "clarification" and result["reason"] == "invalid_value"


def test_conflicting_track_and_section_asks_which_is_meant(year):
    result = plan(subjects_intent(class_name="Std 11", track="Commerce", section="Arts"))

    assert result["status"] == "clarification" and result["reason"] == "conflicting_values"


def test_arts_has_no_approved_list_so_nothing_is_invented(year):
    result = plan(subjects_intent(class_name="Std 11", track="Arts"))

    assert result["status"] == "clarification" and result["reason"] == "missing_catalog_entry"
    assert "changes" not in result and "subjects" not in result


def test_std9_without_a_section_lists_existing_sections(year):
    Section.objects.create(name="B")
    Section.objects.create(name="A")

    result = plan(subjects_intent(class_name="Std 9"))

    assert result["status"] == "clarification" and result["missing"] == ["section"]
    assert result["options"] == ["A", "B"]


def test_std9_requires_a_language_choice(year):
    result = plan(subjects_intent(class_name="Std 9", section="A"))

    assert result["status"] == "clarification" and result["reason"] == "choice_required"
    assert result["options"] == ["Sanskrit", "Hindi"]


def test_std9_rejects_a_language_that_is_not_offered(year):
    result = plan(subjects_intent(class_name="Std 9", section="A", choices=["French"]))

    assert result["status"] == "clarification" and result["reason"] == "invalid_value"


def test_an_invalid_section_name_asks_again(year):
    result = plan(subjects_intent(class_name="Std 10", section="A; DROP TABLE x"))

    assert result["status"] == "clarification" and result["reason"] == "invalid_value"


def test_no_current_academic_year_asks_which_to_use():
    AcademicYear.objects.create(label="2025-26", start_date="2025-06-01", end_date="2026-04-30")

    result = plan(commerce())

    assert result["status"] == "clarification" and result["missing"] == ["academic_year"]
    assert result["options"] == ["2025-26"]


def test_unknown_academic_year_label_asks_again(year):
    result = plan(commerce(academic_year="1999-00"))

    assert result["status"] == "clarification" and result["options"] == ["2026-27"]


# -------------------------------------------------------------- unsupported
@pytest.mark.parametrize(
    "intent",
    [
        {"action": "delete_subject", "name": "Maths"},
        {"action": "run_sql", "sql": "DROP TABLE academics_subject"},
        {"action": "add_class_subjects", "class_name": "Std 8"},
        {"action": "add_class_subjects", "class_name": "Std 11; DROP TABLE academics_subject", "track": "Commerce"},
        {"action": "add_class_subjects", "class_name": 11},
        {"action": "add_class_subjects", "class_name": "Std 9", "section": "A", "choices": "Hindi"},
        {"action": "add_class_subjects", "class_name": "Std 9", "track": "Commerce"},
        {"action": ["add_class"]},
        {},
    ],
)
def test_unsupported_requests_are_rejected_without_a_proposal(year, intent):
    result = plan(intent)

    assert result["status"] == "unsupported" and result["preview"] is True
    assert "changes" not in result
    assert "add_class_subjects" in result["supported_actions"]


@pytest.mark.parametrize("not_a_dict", ["add subjects", 7, None, ["add_class"]])
def test_a_non_object_request_is_unsupported(year, not_a_dict):
    assert plan(not_a_dict)["status"] == "unsupported"


def test_free_form_subject_names_in_a_request_are_ignored(year):
    result = plan(commerce(subjects=["Astrology", "Robotics"]))

    assert set(labels(result, "subject")) == COMMERCE


# ------------------------------------------------------ add_class / add_section
def test_add_class_creates_with_the_right_order(year):
    result = plan({"action": "add_class", "class_name": "Std 12"})

    assert result["changes"] == [{"kind": "class", "action": "create", "label": "Std 12", "order": 12}]
    assert result["counts"] == {"create": 1, "exists": 0, "conflict": 0}


def test_add_class_that_exists_or_is_deleted_or_unknown(year):
    SchoolClass.objects.create(name="Std 9", order=9)
    SchoolClass.objects.create(name="Std 10", order=10).soft_delete()

    assert plan({"action": "add_class", "class_name": "Std 9"})["counts"]["exists"] == 1
    deleted = plan({"action": "add_class", "class_name": "Std 10"})
    assert deleted["blocked"] is True and "deleted" in deleted["changes"][0]["reason"]
    assert plan({"action": "add_class", "class_name": "Std 8"})["status"] == "unsupported"
    assert plan({"action": "add_class"})["status"] == "clarification"


def test_add_section_cases(year):
    Section.objects.create(name="A")
    Section.objects.create(name="B").soft_delete()

    assert plan({"action": "add_section", "section_name": "Commerce"})["counts"]["create"] == 1
    assert plan({"action": "add_section", "section_name": "a"})["counts"]["exists"] == 1
    assert plan({"action": "add_section", "section_name": "B"})["blocked"] is True
    assert plan({"action": "add_section", "section_name": "A;DROP"})["reason"] == "invalid_value"
    assert plan({"action": "add_section", "section_name": "x" * 21})["status"] == "clarification"
    assert plan({"action": "add_section"})["status"] == "clarification"


# ----------------------------------------------------------------- read-only
MODELS = (SchoolClass, Section, Subject, ClassSection, ClassSectionSubject, AcademicYear)


def row_counts():
    return [m.all_with_deleted.count() if hasattr(m, "all_with_deleted") else m.objects.count() for m in MODELS]


def test_planning_never_writes_anything(year):
    build_commerce_school(year, link=False)
    Subject.objects.create(name="Mathematics", code="MATH")
    before = row_counts()
    intents = [
        commerce(),
        subjects_intent(class_name="Std 10", section="A"),
        subjects_intent(class_name="Std 9", section="A", choices=["Sanskrit", "Hindi"]),
        {"action": "add_class", "class_name": "Std 12"},
        {"action": "add_section", "section_name": "Z"},
        {"action": "run_sql"},
        subjects_intent(class_name="Std 11", track="Arts"),
    ]

    with CaptureQueriesContext(connection) as queries:
        results = [plan(i) for i in intents]

    writes = [q["sql"] for q in queries.captured_queries if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))]
    assert writes == []
    assert row_counts() == before
    assert all(r["preview"] is True and "No changes have been made" in r["notice"] for r in results)
