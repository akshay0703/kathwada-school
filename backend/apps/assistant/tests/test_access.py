from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import ClassSection, ClassSectionSubject, SchoolClass, Section, Subject
from apps.accounts.models import Module, PermissionAction, Role, RolePermission, User

URL = "/api/v1/assistant/preview/"
VALID = {"message": "Add Std 11 Commerce subjects"}


@pytest.fixture
def seeded(db):
    """The real seeded roles/modules/permission matrix, exactly as production gets it."""
    call_command("seed_permissions", stdout=StringIO())


def _client_for(role_name=None, superuser=False):
    email = f"{(role_name or 'super').lower()}@example.com"
    if superuser:
        user = User.objects.create_superuser(email=email, password="StrongPass123!")
    else:
        user = User.objects.create_user(email=email, password="StrongPass123!", role=Role.objects.get(name=role_name))
    client = APIClient(enforce_csrf_checks=False)
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestAdminOnlyAccess:
    def test_admin_can_call_preview(self, seeded):
        response = _client_for("Admin").post(URL, VALID, format="json")

        assert response.status_code == 200
        assert response.data["status"] == "not_configured"

    def test_superuser_without_a_role_can_call_preview(self, seeded):
        response = _client_for(superuser=True).post(URL, VALID, format="json")

        assert response.status_code == 200

    @pytest.mark.parametrize("role_name", ["Principal", "Teacher", "Staff", "Student", "Parent"])
    def test_every_non_admin_role_is_denied(self, seeded, role_name):
        response = _client_for(role_name).post(URL, VALID, format="json")

        assert response.status_code == 403

    def test_anonymous_is_denied(self, seeded):
        response = APIClient().post(URL, VALID, format="json")

        assert response.status_code in (401, 403)

    def test_user_with_no_role_is_denied(self, seeded):
        user = User.objects.create_user(email="norole@example.com", password="StrongPass123!")
        client = APIClient(enforce_csrf_checks=False)
        client.force_authenticate(user=user)

        assert client.post(URL, VALID, format="json").status_code == 403

    def test_stays_admin_only_even_if_module_permission_is_granted_to_another_role(self, seeded):
        """Defence in depth: a mistaken RolePermission grant must not open the assistant up."""
        module = Module.objects.get(key="ai_assistant")
        teacher = Role.objects.get(name="Teacher")
        for action in (PermissionAction.VIEW, PermissionAction.CREATE):
            RolePermission.objects.create(role=teacher, module=module, action=action)

        response = _client_for("Teacher").post(URL, VALID, format="json")

        assert response.status_code == 403

    def test_seed_matrix_grants_the_module_to_admin_only(self, seeded):
        rows = RolePermission.objects.filter(module__key="ai_assistant")

        assert {r.role.name for r in rows} == {"Admin"}
        assert {r.action for r in rows} == {PermissionAction.VIEW, PermissionAction.CREATE}

    def test_seeding_twice_creates_no_duplicates(self, seeded):
        before = RolePermission.objects.filter(module__key="ai_assistant").count()
        call_command("seed_permissions", stdout=StringIO())

        assert RolePermission.objects.filter(module__key="ai_assistant").count() == before


@pytest.mark.django_db
class TestRequestValidation:
    @pytest.mark.parametrize("payload", [{}, {"message": ""}, {"message": "   "}, {"message": "x" * 501}, {"message": None}])
    def test_bad_messages_are_rejected(self, seeded, payload):
        response = _client_for("Admin").post(URL, payload, format="json")

        assert response.status_code == 400
        assert "message" in response.data

    def test_message_at_the_length_limit_is_accepted(self, seeded):
        response = _client_for("Admin").post(URL, {"message": "x" * 500}, format="json")

        assert response.status_code == 200

    def test_only_post_is_supported(self, seeded):
        assert _client_for("Admin").get(URL).status_code == 405


@pytest.mark.django_db
def test_preview_is_read_only_and_writes_nothing(seeded):
    """Stage 2 must not modify school configuration data."""
    tables = (SchoolClass, Section, Subject, ClassSection, ClassSectionSubject)
    before = [model.all_with_deleted.count() if hasattr(model, "all_with_deleted") else model.objects.count() for model in tables]

    _client_for("Admin").post(URL, VALID, format="json")

    after = [model.all_with_deleted.count() if hasattr(model, "all_with_deleted") else model.objects.count() for model in tables]
    assert before == after
