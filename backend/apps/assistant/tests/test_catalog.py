import pytest

from apps.assistant import catalog


def test_catalog_is_internally_consistent():
    catalog.validate_catalog()


def test_validation_catches_a_duplicate_code(monkeypatch):
    monkeypatch.setitem(catalog.SUBJECTS, "Extra", {"code": "GUJ"})

    with pytest.raises(ValueError, match="duplicate code"):
        catalog.validate_catalog()


def test_validation_catches_an_unknown_subject_in_an_offering(monkeypatch):
    monkeypatch.setitem(catalog.OFFERINGS[1], "subjects", ["Gujarati", "Klingon"])

    with pytest.raises(ValueError, match="unknown subject"):
        catalog.validate_catalog()


def test_approved_lists_match_exactly_what_the_school_supplied():
    """Pins the supplied data, so an accidental edit to a subject list is caught."""
    std9 = catalog.offering_for("Std 9", None)
    assert std9["subjects"] == ["Gujarati", "English", "Maths", "Science", "Social Science"]
    assert std9["choose_from"] == [{"label": "Sanskrit/Hindi", "options": ["Sanskrit", "Hindi"]}]
    assert catalog.offering_for("Std 10", None)["subjects"] == [
        "Gujarati", "English", "Maths", "Science", "Sanskrit", "Social Science", "Hindi",
    ]
    commerce = ["Gujarati", "English", "Economics", "Statistics", "Accountancy", "Business Administration"]
    assert catalog.offering_for("Std 11", "Commerce")["subjects"] == commerce
    assert catalog.offering_for("Std 12", "Commerce")["subjects"] == commerce


def test_arts_is_a_known_stream_with_no_approved_list_yet():
    assert "Arts" in catalog.streams_for("Std 11")
    assert catalog.offering_for("Std 11", "Arts") is None
    assert catalog.offering_for("Std 12", "Arts") is None


def test_classes_and_school_profile():
    assert catalog.class_names() == ["Std 9", "Std 10", "Std 11", "Std 12"]
    assert catalog.SCHOOL == {"board": "GSEB", "medium": "Gujarati"}
    assert catalog.streams_for("Std 9") == [] and catalog.streams_for("Std 10") == []
