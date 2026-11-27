import pytest
from django.contrib.auth.models import Group

from users.models import Role
from users.permissions import has_role, user_roles

ROLE_PAGES = {
    # url: roles allowed (everyone else gets 403)
    "/patients/": {"admin", "receptionist", "doctor"},
    "/patients/new/": {"admin", "receptionist"},
    "/appointments/book/": {"admin", "receptionist", "patient"},
    "/appointments/calendar/": {"admin", "receptionist", "doctor"},
    "/availability/": {"doctor"},
}
OPEN_TO_ALL = ["/dashboard/", "/appointments/", "/prescriptions/", "/invoices/", "/doctors/", "/profile/"]


@pytest.fixture
def users(admin_user, receptionist, doctor, patient):
    return {"admin": admin_user, "receptionist": receptionist, "doctor": doctor, "patient": patient}


def test_role_is_mirrored_into_exactly_one_group(patient):
    assert list(patient.groups.values_list("name", flat=True)) == ["patient"]
    patient.role = Role.RECEPTIONIST
    patient.save()
    assert list(patient.groups.values_list("name", flat=True)) == ["receptionist"]


def test_permissions_read_groups_not_the_role_field(patient):
    patient.groups.add(Group.objects.get(name="doctor"))
    assert has_role(patient, Role.DOCTOR)


def test_superuser_counts_as_admin(db, django_user_model):
    root = django_user_model.objects.create_superuser("root", "root@example.com", "x", role=Role.PATIENT)
    assert Role.ADMIN in user_roles(root)


def test_anonymous_has_no_roles(rf):
    from django.contrib.auth.models import AnonymousUser

    assert user_roles(AnonymousUser()) == set()


@pytest.mark.parametrize("url,allowed", ROLE_PAGES.items())
def test_role_gated_pages(client, users, url, allowed):
    for role, user in users.items():
        client.force_login(user)
        expected = 200 if role in allowed else 403
        assert client.get(url).status_code == expected, (role, url)


@pytest.mark.parametrize("url", OPEN_TO_ALL)
def test_shared_pages_render_for_every_role(client, users, url):
    for user in users.values():
        client.force_login(user)
        assert client.get(url).status_code == 200


@pytest.mark.parametrize("url", ["/dashboard/", "/appointments/", "/patients/"])
def test_anonymous_users_are_sent_to_login(client, db, url):
    response = client.get(url)
    assert response.status_code == 302
    assert response.url.startswith("/login/")


def test_patient_cannot_see_someone_elses_appointment(client, appointment, other_patient):
    client.force_login(other_patient)
    assert client.get(f"/appointments/{appointment.pk}/").status_code == 404


def test_doctor_cannot_see_another_doctors_appointment(client, appointment, other_doctor):
    client.force_login(other_doctor)
    assert client.get(f"/appointments/{appointment.pk}/").status_code == 404


def test_doctor_sees_only_own_patients(client, appointment, other_doctor, doctor):
    client.force_login(other_doctor)
    assert client.get(f"/patients/{appointment.patient.pk}/").status_code == 404
    client.force_login(doctor)
    assert client.get(f"/patients/{appointment.patient.pk}/").status_code == 200


def test_patient_cannot_cancel_after_check_in(client, checked_in, patient):
    client.force_login(patient)
    client.post(f"/appointments/{checked_in.pk}/cancel/")
    checked_in.refresh_from_db()
    assert checked_in.status == "checked_in"


def test_status_change_requires_post(client, appointment, receptionist):
    client.force_login(receptionist)
    assert client.get(f"/appointments/{appointment.pk}/check-in/").status_code == 405


def test_unknown_status_action_is_forbidden(client, appointment, receptionist):
    client.force_login(receptionist)
    assert client.post(f"/appointments/{appointment.pk}/complete/").status_code == 403


def test_patient_cannot_mark_invoice_paid(client, checked_in, doctor, patient):
    from appointments.services import transition

    transition(checked_in, "completed", doctor)
    client.force_login(patient)
    response = client.post(f"/invoices/{checked_in.invoice.pk}/pay/", {"payment_method": "cash"})
    assert response.status_code == 403
