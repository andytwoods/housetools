import json
from datetime import timedelta

import pytest
from django.utils import timezone

from tv.models import TvMessage

pytestmark = pytest.mark.django_db
AUTH = {"HTTP_AUTHORIZATION": "Bearer secret"}


@pytest.fixture(autouse=True)
def token(settings):
    settings.TV_RELAY_TOKEN = "secret"


def _next(client, **headers):
    return client.post("/tv/next/", **headers)


def test_next_rejects_bad_token(client):
    assert _next(client, HTTP_AUTHORIZATION="Bearer nope").status_code == 403


def test_next_refuses_everything_when_token_unset(client, settings):
    settings.TV_RELAY_TOKEN = ""
    assert _next(client, HTTP_AUTHORIZATION="Bearer ").status_code == 403


def test_next_empty_queue(client):
    assert json.loads(_next(client, **AUTH).content) == {"ok": True, "message": None}


def test_next_claims_oldest_once(client):
    first = TvMessage.objects.create(text="one")
    TvMessage.objects.create(text="two", mode="alert")
    body = json.loads(_next(client, **AUTH).content)
    assert body["message"] == {"id": first.id, "text": "one", "mode": "toast", "chime": False}
    assert json.loads(_next(client, **AUTH).content)["message"]["text"] == "two"
    assert json.loads(_next(client, **AUTH).content)["message"] is None


def test_next_drops_stale(client):
    old = TvMessage.objects.create(text="late")
    TvMessage.objects.filter(id=old.id).update(created=timezone.now() - timedelta(minutes=11))
    assert json.loads(_next(client, **AUTH).content)["message"] is None
    assert TvMessage.objects.get(id=old.id).result.startswith("dropped")


def test_result_recorded(client):
    m = TvMessage.objects.create(text="x")
    r = client.post("/tv/result/", {"id": m.id, "result": "shown"}, **AUTH)
    assert json.loads(r.content) == {"ok": True}
    assert TvMessage.objects.get(id=m.id).result == "shown"


def test_result_rejects_bad_token(client):
    assert client.post("/tv/result/", {"id": 1, "result": "x"}).status_code == 403


def test_panel_needs_login(client):
    assert client.post("/tv/", {"text": "hi"}).status_code == 302
    assert not TvMessage.objects.exists()


def test_panel_queues_and_cleans(admin_client):
    r = admin_client.post("/tv/", {"text": "  Dinner \n is   ready ", "mode": "bogus"})
    assert r.status_code == 200
    m = TvMessage.objects.get()
    assert (m.text, m.mode) == ("Dinner is ready", "toast")


def test_panel_rejects_empty(admin_client):
    admin_client.post("/tv/", {"text": "   "})
    assert not TvMessage.objects.exists()


def test_panel_pause_with_chime(admin_client, client):
    admin_client.post("/tv/", {"text": "Come here", "mode": "pause", "chime": "on"})
    m = TvMessage.objects.get()
    assert (m.mode, m.chime) == ("pause", True)
    body = json.loads(_next(client, **AUTH).content)
    assert body["message"]["mode"] == "pause" and body["message"]["chime"] is True
