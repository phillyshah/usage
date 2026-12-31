"""The effort lever (app/pipeline/vision.py + scripts/effort_sweep.py).

`output_config.effort` was hardcoded to "high" from 2.20.0 to 2.37.2. It is now
a setting, because effort scales thinking, thinking is billed as output, and
output is the majority of what an escalated read costs — so it is the one lever
on escalation spend worth measuring. These tests pin three things:

  1. The default still sends "high", so making it settable changed no bill.
  2. A bad value never reaches the API. A 400 on this parameter empties a whole
     batch — that is the 2.20.0 budget_tokens failure with a new name.
  3. The preflight sends the same effort as the real read, or it cannot catch
     a rejected parameter, which is the only reason the preflight exists.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.pipeline import vision


def _fake_response():
    return SimpleNamespace(
        content=[SimpleNamespace(
            type="text",
            text='{"header": {}, "lines": [], "freight": null, "grand_total": null}')],
        usage=SimpleNamespace(input_tokens=50, output_tokens=20,
                              cache_read_input_tokens=0,
                              cache_creation_input_tokens=0),
    )


def _read(effort_setting="high", effort_arg=None):
    fake = MagicMock()
    fake.messages.create.return_value = _fake_response()
    with patch.object(vision.settings, "vision_provider", "anthropic"), \
         patch.object(vision.settings, "anthropic_api_key", "sk-test"), \
         patch.object(vision.settings, "offline_mode", False), \
         patch.object(vision.settings, "vision_effort", effort_setting), \
         patch("anthropic.Anthropic", return_value=fake):
        vision.extract_handwritten(b"fake-jpeg-bytes", effort=effort_arg)
    return fake.messages.create.call_args.kwargs


def test_the_default_is_still_high():
    """Making effort settable must not have moved anyone's bill."""
    assert vision.settings.vision_effort == "high"
    assert _read()["output_config"] == {"effort": "high"}


@pytest.mark.parametrize("level", vision.EFFORT_LEVELS)
def test_every_accepted_level_reaches_the_request(level):
    assert _read(effort_setting=level)["output_config"] == {"effort": level}


def test_a_per_call_override_beats_the_setting():
    """The sweep sends several levels in one run without editing config."""
    assert _read(effort_setting="high", effort_arg="low")[
        "output_config"] == {"effort": "low"}


@pytest.mark.parametrize("bad", ["higher", "none", "7", "medium-ish"])
def test_a_bad_value_never_reaches_the_api(bad, caplog):
    """A 400 on this parameter empties a whole batch. Fall back AND say so —
    silently sending "high" would hide a VISION_EFFORT nobody's change took."""
    import logging

    with caplog.at_level(logging.ERROR, logger="pipeline.vision"):
        sent = _read(effort_setting=bad)["output_config"]["effort"]
    assert sent == vision.EFFORT_FALLBACK
    assert any("unknown effort" in r.getMessage() for r in caplog.records), \
        f"a rejected {bad!r} must be logged, not swallowed"


def test_whitespace_and_case_are_tolerated():
    assert vision.effort_level("  LOW  ") == "low"


def test_an_empty_setting_falls_back_rather_than_sending_nothing():
    assert vision.effort_level("") == vision.EFFORT_FALLBACK
    assert vision.effort_level(None) == vision.EFFORT_FALLBACK


def test_the_preflight_sends_the_same_effort_as_the_real_read():
    """Two copies of the request shape would drift; the drift is invisible
    until a batch fails. 2.20.0 is the entry in the work log."""
    fake = MagicMock()
    with patch.object(vision.settings, "anthropic_api_key", "sk-test"), \
         patch.object(vision.settings, "vision_effort", "low"), \
         patch("anthropic.Anthropic", return_value=fake):
        vision._call_anthropic(b"", "image/jpeg", probe=True)
    assert fake.messages.create.call_args.kwargs["output_config"] == {
        "effort": "low"}


def test_openrouter_accepts_effort_and_does_not_send_it():
    """The two transports stay interchangeable. OpenAI chat-completions has no
    effort parameter, so passing one through would be a 400 on the primary."""
    fake = MagicMock()
    fake.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(
            finish_reason="stop",
            message=SimpleNamespace(
                content='{"header": {}, "lines": [], "freight": null,'
                        ' "grand_total": null}'))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        model="qwen/qwen3-vl-235b-a22b-instruct",
    )
    with patch.object(vision.settings, "vision_provider", "openrouter"), \
         patch.object(vision.settings, "openrouter_api_key", "or-test"), \
         patch.object(vision.settings, "offline_mode", False), \
         patch("openai.OpenAI", return_value=fake):
        out = vision.extract_handwritten(b"fake", effort="low")
    assert not out.get("error")
    assert "effort" not in fake.chat.completions.create.call_args.kwargs
    assert "output_config" not in fake.chat.completions.create.call_args.kwargs


def test_the_sweep_refuses_to_write_inside_the_repo(tmp_path, capsys):
    """Its output carries extracted ticket field values. .gitignore blocks
    ticket images, not a TSV of the prices read off them."""
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parent.parent
    r = subprocess.run(
        [sys.executable, "scripts/effort_sweep.py", str(tmp_path),
         "--out", str(repo / "sweep-out")],
        cwd=repo, capture_output=True, text=True)
    assert r.returncode == 2
    assert "refusing to write inside the repo" in r.stdout


def test_the_sweep_rejects_an_unknown_level_before_spending(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parent.parent
    r = subprocess.run(
        [sys.executable, "scripts/effort_sweep.py", str(tmp_path),
         "--levels", "low,blazing", "--out", str(tmp_path / "out")],
        cwd=repo, capture_output=True, text=True)
    assert r.returncode == 2
    assert "blazing" in r.stdout
