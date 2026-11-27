import re
import tomllib
from pathlib import Path

import pytest

from appointments.models import Appointment
from users.models import User

ROOT = Path(__file__).resolve().parent.parent
URL = "/cron/reseed/"


def normalise(requirement):
    """Lower-case the package name and unify -, _ and . so 'djangorestframework_simplejwt' == '...-simplejwt'."""
    requirement = requirement.split("#", 1)[0].strip().replace(" ", "")
    name, rest = re.match(r"^([A-Za-z0-9._-]+)(.*)$", requirement).groups()
    return re.sub(r"[-_.]+", "-", name).lower() + rest.lower()


def test_requirements_txt_matches_pyproject_dependencies():
    txt = {
        normalise(line)
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith(("#", "-"))
    }
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    toml = {normalise(dep) for dep in pyproject["project"]["dependencies"]}
    assert txt == toml, f"Only in requirements.txt: {sorted(txt - toml)}; only in pyproject.toml: {sorted(toml - txt)}"


def test_normalise_treats_separators_and_case_alike():
    assert normalise("djangorestframework_simplejwt==5.5.1") == normalise("DjangoRestFramework-SimpleJWT==5.5.1")
    assert normalise("psycopg[binary]==3.3.9  # driver") == "psycopg[binary]==3.3.9"


@pytest.fixture
def cron_secret(settings):
    settings.CRON_SECRET = "s3cret-token"
    settings.DEMO_MODE = True
    return settings.CRON_SECRET


def test_reseed_is_hidden_without_a_configured_secret(client, settings, db):
    settings.CRON_SECRET = ""
    assert client.get(URL, HTTP_AUTHORIZATION="Bearer ").status_code == 404


def test_reseed_is_hidden_when_demo_mode_is_off(client, settings, cron_secret, db):
    settings.DEMO_MODE = False
    assert client.get(URL, HTTP_AUTHORIZATION=f"Bearer {cron_secret}").status_code == 404


@pytest.mark.parametrize("header", [None, "Bearer wrong", "s3cret-token", "Bearer s3cret-token-extra"])
def test_reseed_rejects_bad_tokens(client, cron_secret, db, header):
    kwargs = {"HTTP_AUTHORIZATION": header} if header else {}
    assert client.get(URL, **kwargs).status_code == 401
    assert not User.objects.exists()


def test_reseed_only_accepts_get(client, cron_secret, db):
    assert client.post(URL, HTTP_AUTHORIZATION=f"Bearer {cron_secret}").status_code == 405


def test_reseed_rebuilds_demo_data(client, cron_secret, patient, appointment):
    response = client.get(URL, HTTP_AUTHORIZATION=f"Bearer {cron_secret}")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response["Cache-Control"].startswith("max-age=0")
    assert not User.objects.filter(pk=patient.pk).exists()
    assert User.objects.filter(username="doctor").exists()
    assert Appointment.objects.filter(start__date__gte=appointment.start.date()).exists()
