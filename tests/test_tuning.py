"""The reading-quality levers (app/tuning.py).

Two settings decide how accurate the reading is and what it costs: how large a
picture the AI reader gets, and whether barcodes are scanned twice. Both were
`.env` values, so moving either meant a terminal, an edit and a redeploy — and
that is the wrong gate on a business judgement about money and waiting.

These tests pin the three things that make a lever trustworthy: it actually
takes effect, it says where the live value came from, and it cannot be set to
something that quietly breaks the reading.
"""
import pytest
from fastapi.testclient import TestClient

from app import tuning
from app.config import settings
from app.db import db
from app.main import app
from app.pipeline import barcode, preprocess

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean():
    for key in ("vision_max_edge", "barcode_extra_scales"):
        db.set_app_setting(tuning.PREFIX + key, "")
    tuning.forget()
    yield
    db.set_app_setting(tuning.PREFIX + "vision_max_edge", "")
    db.set_app_setting(tuning.PREFIX + "barcode_extra_scales", "")
    tuning.forget()


# ---------------------------------------------------------------------------
# A lever that does nothing is worse than no lever
# ---------------------------------------------------------------------------
def test_saving_the_picture_size_changes_what_the_pipeline_uses():
    tuning.save(vision_edge=3000)
    assert preprocess.vision_max_edge() == 3000


def test_turning_off_the_second_barcode_pass_changes_the_pipeline():
    tuning.save(second_barcode_pass=False)
    assert barcode._extra_scales() == []
    tuning.save(second_barcode_pass=True)
    assert barcode._extra_scales() == [0.6]


def test_a_change_takes_effect_without_waiting_for_the_cache():
    """Somebody who just pressed Save must not wonder whether it worked."""
    tuning.save(vision_edge=1600)
    assert preprocess.vision_max_edge() == 1600
    tuning.save(vision_edge=2800)
    assert preprocess.vision_max_edge() == 2800


# ---------------------------------------------------------------------------
# It must say which setting is winning
# ---------------------------------------------------------------------------
def test_an_untouched_lever_reports_the_servers_value():
    state = tuning.state()
    assert state["vision_max_edge"]["source"] == "server"
    assert state["vision_max_edge"]["value"] == int(settings.vision_max_edge)


def test_a_saved_lever_says_it_is_overriding_the_server():
    """This inverts CLAUDE.md's usual rule that .env beats the code, for these
    two keys. A lever that silently lost to a .env line would be a trap."""
    state = tuning.save(vision_edge=1800)
    assert state["vision_max_edge"]["source"] == "panel"
    assert state["vision_max_edge"]["server_value"] == int(settings.vision_max_edge)


# ---------------------------------------------------------------------------
# It cannot be set to something that quietly ruins the reading
# ---------------------------------------------------------------------------
def test_a_size_that_would_not_be_readable_is_refused():
    with pytest.raises(ValueError) as caught:
        tuning.save(vision_edge=400)
    assert "readable" in str(caught.value)


def test_a_size_with_no_measured_benefit_is_refused():
    with pytest.raises(ValueError):
        tuning.save(vision_edge=9000)


def test_a_stored_value_out_of_range_is_ignored_rather_than_obeyed():
    """Hand-edited rows, an older build's bounds, a typo in the table — the
    pipeline falls back rather than reading tickets at 50 pixels."""
    db.set_app_setting(tuning.PREFIX + "vision_max_edge", "50")
    tuning.forget()
    assert tuning.vision_max_edge() == int(settings.vision_max_edge)


def test_a_stored_value_that_is_not_a_number_is_ignored():
    db.set_app_setting(tuning.PREFIX + "vision_max_edge", "big please")
    tuning.forget()
    assert tuning.vision_max_edge() == int(settings.vision_max_edge)


def test_a_datastore_failure_never_stops_a_read(monkeypatch):
    """A tuning lookup is a preference. It must not be the thing that stops a
    batch — that is the whole lesson of the storage week."""
    def boom(_key):
        raise RuntimeError("supabase is unhappy")

    tuning.forget()
    monkeypatch.setattr(db, "get_app_setting", boom)
    assert tuning.vision_max_edge() == int(settings.vision_max_edge)
    assert preprocess.vision_max_edge() == int(settings.vision_max_edge)


# ---------------------------------------------------------------------------
# The screen can say what a choice costs
# ---------------------------------------------------------------------------
def test_the_small_print_figure_matches_the_measurement():
    """1600 is what gave ~12.6px and a dropped character in a real REF."""
    assert round(tuning.small_print_px(1600), 1) == 12.6
    assert round(tuning.small_print_px(2400), 1) == 18.9


def test_cost_grows_with_area_not_with_the_edge():
    a, b = tuning.usd_per_1000(1200), tuning.usd_per_1000(2400)
    if a is not None and b is not None:
        assert round(b / a) == 4, "doubling the edge is four times the pixels"


def test_an_unpriced_model_reports_no_cost_rather_than_zero():
    from unittest.mock import patch

    from app.pipeline import vision

    with patch.object(vision, "vision_configuration",
                      return_value=({"model": "nobody/prices-this"}, None)):
        assert tuning.usd_per_1000(2400) is None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
def test_the_route_returns_the_levers_and_their_bounds():
    body = client.get("/settings/reading").json()
    assert body["vision_max_edge"]["min"] < body["vision_max_edge"]["max"]
    assert "second_barcode_pass" in body


def test_the_route_saves_and_reports_the_new_state():
    body = client.put("/settings/reading",
                      json={"vision_max_edge": 2600}).json()
    assert body["vision_max_edge"]["value"] == 2600
    assert preprocess.vision_max_edge() == 2600


def test_a_refused_value_comes_back_as_a_readable_sentence():
    r = client.put("/settings/reading", json={"vision_max_edge": 100})
    assert r.status_code == 400
    assert isinstance(r.json()["detail"], str)
    assert "pixels" in r.json()["detail"]


def test_an_empty_body_changes_nothing():
    before = client.get("/settings/reading").json()
    after = client.put("/settings/reading", json={}).json()
    assert before["vision_max_edge"]["value"] == after["vision_max_edge"]["value"]
