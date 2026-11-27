import pytest

from appointments.models import Appointment

from .conftest import PASSWORD, slot


def auth(api, user):
    response = api.post("/api/auth/token/", {"username": user.username, "password": PASSWORD}, format="json")
    assert response.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return api


def test_jwt_login_rejects_bad_password(api, patient):
    response = api.post("/api/auth/token/", {"username": patient.username, "password": "nope"}, format="json")
    assert response.status_code == 401


def test_jwt_refresh(api, patient):
    tokens = api.post("/api/auth/token/", {"username": patient.username, "password": PASSWORD}, format="json").data
    response = api.post("/api/auth/token/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert response.status_code == 200 and "access" in response.data


def test_api_requires_authentication(api, db):
    assert api.get("/api/appointments/").status_code == 401


def test_patient_books_via_api(api, patient, doctor):
    auth(api, patient)
    start = slot(2, 9, 30)
    response = api.post("/api/appointments/", {"doctor": doctor.pk, "start": start.isoformat()}, format="json")
    assert response.status_code == 201, response.data
    assert response.data["patient"]["id"] == patient.pk
    assert response.data["status"] == "booked"


def test_double_booking_via_api_returns_409(api, appointment, other_patient, doctor):
    auth(api, other_patient)
    response = api.post(
        "/api/appointments/", {"doctor": doctor.pk, "start": appointment.start.isoformat()}, format="json"
    )
    assert response.status_code == 409


def test_staff_must_name_a_patient(api, receptionist, doctor):
    auth(api, receptionist)
    response = api.post("/api/appointments/", {"doctor": doctor.pk, "start": slot(1).isoformat()}, format="json")
    assert response.status_code == 400
    assert "patient" in response.data


def test_receptionist_books_for_patient(api, receptionist, doctor, patient):
    auth(api, receptionist)
    response = api.post(
        "/api/appointments/",
        {"doctor": doctor.pk, "patient": patient.pk, "start": slot(1, 11).isoformat(), "reason": "Walk-in"},
        format="json",
    )
    assert response.status_code == 201
    assert Appointment.objects.get(pk=response.data["id"]).booked_by == receptionist


def test_doctors_cannot_book(api, doctor, other_doctor):
    auth(api, doctor)
    response = api.post("/api/appointments/", {"doctor": other_doctor.pk, "start": slot(1).isoformat()}, format="json")
    assert response.status_code == 403


def test_list_is_scoped_to_caller(api, appointment, other_patient):
    auth(api, other_patient)
    assert api.get("/api/appointments/").data["count"] == 0


def test_list_filters(api, appointment, receptionist):
    auth(api, receptionist)
    assert api.get("/api/appointments/?status=booked").data["count"] == 1
    assert api.get("/api/appointments/?status=completed").data["count"] == 0
    assert api.get(f"/api/appointments/?date={appointment.start.date()}").data["count"] == 1
    assert api.get(f"/api/appointments/?doctor={appointment.doctor_id}").data["count"] == 1


def test_check_in_then_complete_flow(api, appointment, receptionist, doctor):
    auth(api, receptionist)
    assert api.post(f"/api/appointments/{appointment.pk}/check-in/").data["status"] == "checked_in"
    api.credentials()
    auth(api, doctor)
    response = api.post(f"/api/appointments/{appointment.pk}/complete/", {"notes": "All good"}, format="json")
    assert response.status_code == 200
    assert response.data["status"] == "completed"
    assert response.data["notes"] == "All good"


def test_invalid_transition_returns_400(api, appointment, patient):
    auth(api, patient)
    assert api.post(f"/api/appointments/{appointment.pk}/check-in/").status_code == 400


def test_patient_cancels_via_api(api, appointment, patient):
    auth(api, patient)
    assert api.post(f"/api/appointments/{appointment.pk}/cancel/").data["status"] == "cancelled"


@pytest.mark.parametrize("who,status", [("receptionist", 200), ("doctor", 200), ("patient", 403)])
def test_patient_directory_access(api, request, appointment, who, status):
    auth(api, request.getfixturevalue(who))
    assert api.get("/api/patients/").status_code == status


def test_doctor_has_read_only_patient_access(api, doctor, appointment):
    auth(api, doctor)
    assert api.get("/api/patients/").data["count"] == 1
    response = api.post("/api/patients/", {"first_name": "A", "last_name": "B"}, format="json")
    assert response.status_code == 403


def test_front_desk_registers_patient(api, receptionist):
    auth(api, receptionist)
    response = api.post(
        "/api/patients/", {"first_name": "Nisha", "last_name": "Patel", "phone": "9876543210"}, format="json"
    )
    assert response.status_code == 201
    assert response.data["username"] == "nishapatel"


def test_patient_search(api, receptionist, patient, other_patient):
    auth(api, receptionist)
    assert api.get("/api/patients/?q=sita").data["count"] == 1


def test_me_endpoint(api, patient, doctor):
    auth(api, patient)
    assert api.get("/api/patients/me/").data["username"] == patient.username
    api.credentials()
    auth(api, doctor)
    assert api.get("/api/patients/me/").status_code == 403


def test_slots_endpoint(api, patient, doctor, appointment):
    auth(api, patient)
    response = api.get(f"/api/doctors/{doctor.pk}/slots/?date={appointment.start.date()}")
    assert response.status_code == 200
    assert len(response.data) == 5
    assert api.get(f"/api/doctors/{doctor.pk}/slots/").status_code == 400


def test_doctor_directory(api, patient, doctor):
    auth(api, patient)
    data = api.get("/api/doctors/").data
    assert data[0]["name"] == "Dr. Asha Rao"


def test_openapi_schema_builds(client, db):
    response = client.get("/api/schema/")
    assert response.status_code == 200
    assert b"/api/appointments/" in response.content
