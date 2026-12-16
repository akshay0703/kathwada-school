from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import (
    AcademicYear,
    ClassSection,
    ClassSectionSubject,
    SchoolClass,
    Section,
    Subject,
)
from apps.accounts.models import Role, User

URL = "/api/v1/assistant/preview/"
INTENT = {"action": "add_class_subjects", "class_name": "Std 11", "track": "Commerce"}


@pytest.fixture
def seeded(db):
    call_command("seed_permissions", stdout=StringIO())
    AcademicYear.objects.create(label="2026-27", start_date="2026-06-01", end_date="2027-04-30", is_current=True)


def client_for(role_name):
    user = User.objects.create_user(email=f"{role_name.lower()}@example.com", password="StrongPass123!", role=Role.objects.get(name=role_name))
    client = APIClient(enforce_csrf_checks=False)
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestPreviewEndpoint:
    def test_admin_gets_a_read_only_proposal(self, seeded):
        response = client_for("Admin").post(URL, {"message": "Add Std 11 Commerce subjects", "intent": INTENT}, format="json")

        assert response.status_code == 200
        assert response.data["status"] == "proposal"
        assert response.data["preview"] is True
        assert response.data["counts"]["create"] == 15

    def test_message_without_an_intent_is_still_not_configured(self, seeded):
        response = client_for("Admin").post(URL, {"message": "Add Std 11 Commerce subjects"}, format="json")

        assert response.data["status"] == "not_configured"

    @pytest.mark.parametrize("role_name", ["Principal", "Teacher", "Staff", "Student", "Parent"])
    def test_non_admins_cannot_reach_the_planner(self, seeded, role_name):
        response = client_for(role_name).post(URL, {"message": "x", "intent": INTENT}, format="json")

        assert response.status_code == 403

    def test_anonymous_cannot_reach_the_planner(self, seeded):
        assert APIClient().post(URL, {"message": "x", "intent": INTENT}, format="json").status_code in (401, 403)

    def test_unsupported_action_returns_a_friendly_result_not_an_error(self, seeded):
        response = client_for("Admin").post(URL, {"message": "x", "intent": {"action": "run_sql"}}, format="json")

        assert response.status_code == 200 and response.data["status"] == "unsupported"

    def test_clarification_is_returned_for_incomplete_requests(self, seeded):
        response = client_for("Admin").post(
            URL, {"message": "x", "intent": {"action": "add_class_subjects", "class_name": "Std 11"}}, format="json"
        )

        assert response.status_code == 200 and response.data["status"] == "clarification"

    @pytest.mark.parametrize("intent", ["Std 11", ["add_class"], 5])
    def test_intent_must_be_an_object(self, seeded, intent):
        response = client_for("Admin").post(URL, {"message": "x", "intent": intent}, format="json")

        assert response.status_code == 400 and "intent" in response.data

    def test_oversized_intent_is_rejected(self, seeded):
        response = client_for("Admin").post(URL, {"message": "x", "intent": {"action": "add_class", "pad": "x" * 3000}}, format="json")

        assert response.status_code == 400

    def test_the_endpoint_writes_nothing(self, seeded):
        models = (SchoolClass, Section, Subject, ClassSection, ClassSectionSubject)
        before = [m.all_with_deleted.count() if hasattr(m, "all_with_deleted") else m.objects.count() for m in models]

        client_for("Admin").post(URL, {"message": "x", "intent": INTENT}, format="json")

        after = [m.all_with_deleted.count() if hasattr(m, "all_with_deleted") else m.objects.count() for m in models]
        assert before == after
