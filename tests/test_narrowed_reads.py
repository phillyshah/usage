"""A rung is asked only for the cells still red (app/pipeline/vision.py).

Every rung used to re-read the whole ticket and return the whole JSON even
when one cell was red, because USER_INSTRUCTION was static. Output tokens are
the majority of what an escalated read costs — the image input is fixed at
Anthropic's visual-token cap — so asking for less is the one saving here that
does not trade reading quality away: the model still sees the whole page.

The hazard this buys, and the reason _merge_lines exists, is ALIGNMENT. The
merge pairs rows between the two reads. A re-read that returns only the rows
where the asked-for field was missing would put a price against the wrong
implant — and a price on the wrong line reconciles against the grand total,
so nobody looks again. That is worse than no price. The pairing tests below
are the point of this file.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.pipeline import vision


def _cell(v, conf="high"):
    return {"value": v, "confidence": conf}


# --------------------------------------------------------------------------
# The instruction itself
# --------------------------------------------------------------------------

def test_it_names_only_the_fields_asked_for():
    out = vision.narrowed_instruction({"surgeon", "unit_price"})
    assert "surgeon, unit_price" in out
    assert "hospital" not in out


def test_it_demands_every_line_and_its_index():
    """Without this the merge has nothing to align on."""
    out = vision.narrowed_instruction({"unit_price"})
    assert "EVERY line" in out
    assert '"index"' in out
    assert "wrong implant" in out


def test_a_line_carrying_only_an_index_merges_without_erasing_anything():
    """What the instruction now asks for on a line with nothing to report."""
    primary = {"header": {}, "lines": [
        {"index": 0, "ref": _cell("A-1"), "unit_price": _cell(100)},
        {"index": 1, "ref": _cell("B-2"), "unit_price": _cell(None, "low")}]}
    escalated = {"lines": [{"index": 0}, {"index": 1, "unit_price": _cell(250)}]}
    out = vision.merge_reads(primary, escalated)
    assert [l["ref"]["value"] for l in out["lines"]] == ["A-1", "B-2"]
    assert [l["unit_price"]["value"] for l in out["lines"]] == [100, 250]


def test_omitted_top_level_keys_fall_back_to_the_earlier_read():
    """A narrowed read sends no header, freight or grand_total at all."""
    primary = {
        "header": {"surgeon": _cell("Montijo"), "hospital": _cell("Enloe")},
        "freight": _cell(50), "grand_total": _cell(5990),
        "lines": [{"index": 0, "unit_price": _cell(None, "low")}]}
    escalated = {"lines": [{"index": 0, "unit_price": _cell(1300)}]}
    out = vision.merge_reads(primary, escalated)
    assert out["header"]["surgeon"]["value"] == "Montijo"
    assert out["header"]["hospital"]["value"] == "Enloe"
    assert out["freight"]["value"] == 50
    assert out["grand_total"]["value"] == 5990
    assert out["lines"][0]["unit_price"]["value"] == 1300


def test_an_omitted_header_field_keeps_the_earlier_value():
    primary = {"header": {"surgeon": _cell("Montijo"),
                          "hospital": _cell(None, "low")},
               "lines": []}
    escalated = {"header": {"hospital": _cell("Oroville")}, "lines": []}
    out = vision.merge_reads(primary, escalated)
    assert out["header"]["surgeon"]["value"] == "Montijo"
    assert out["header"]["hospital"]["value"] == "Oroville"


def test_it_asks_for_the_other_keys_to_be_OMITTED_not_nulled():
    """The whole saving is here. Null-filling the unasked fields measured at
    90-92% of the full response — the {"value": null, "confidence": "low"}
    wrapper costs nearly what a real answer costs. Omitting them takes a
    6-line ticket's written JSON from ~577 tokens to ~95."""
    out = vision.narrowed_instruction({"surgeon"})
    assert "OMIT every other key" in out
    assert "do not include it with a null value" in out
    assert "do not restate" in out


def test_an_empty_gap_set_falls_back_to_the_full_instruction():
    """A narrowed read naming no field comes back as an empty object."""
    assert vision.narrowed_instruction(set()) == vision.USER_INSTRUCTION
    assert vision.narrowed_instruction(None) == vision.USER_INSTRUCTION


def test_a_field_this_prompt_does_not_have_is_not_asked_for():
    """Asking for a key the Shape block never defines invites an invented one."""
    assert vision.narrowed_instruction({"nonsense"}) == vision.USER_INSTRUCTION
    out = vision.narrowed_instruction({"surgeon", "nonsense"})
    assert "surgeon" in out and "nonsense" not in out


def test_the_field_list_is_ordered_so_two_identical_gaps_cache_alike():
    a = vision.narrowed_instruction({"surgeon", "hospital"})
    b = vision.narrowed_instruction({"hospital", "surgeon"})
    assert a == b


# --------------------------------------------------------------------------
# It reaches the wire
# --------------------------------------------------------------------------

def _anthropic_read(**kw):
    fake = MagicMock()
    fake.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(
            type="text",
            text='{"header": {}, "lines": [], "freight": null,'
                 ' "grand_total": null}')],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1,
                              cache_read_input_tokens=0,
                              cache_creation_input_tokens=0),
    )
    with patch.object(vision.settings, "vision_provider", "anthropic"), \
         patch.object(vision.settings, "anthropic_api_key", "sk-test"), \
         patch.object(vision.settings, "offline_mode", False), \
         patch("anthropic.Anthropic", return_value=fake):
        vision.extract_handwritten(b"img", **kw)
    content = fake.messages.create.call_args.kwargs["messages"][0]["content"]
    return next(b["text"] for b in content if b["type"] == "text")


def test_the_narrowed_text_is_what_anthropic_receives():
    assert "surgeon" in _anthropic_read(fields={"surgeon"})


def test_no_gaps_means_the_unchanged_instruction():
    """A primary read must be byte-identical to what shipped before, or the
    cached system prefix is the only thing left that is stable."""
    assert _anthropic_read() == vision.USER_INSTRUCTION


def test_openrouter_gets_the_narrowed_text_too():
    """A rung can be an OpenRouter model; the transports stay interchangeable."""
    fake = MagicMock()
    fake.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(
            content='{"header": {}, "lines": [], "freight": null,'
                    ' "grand_total": null}'))],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
        model="qwen/qwen3-vl-235b-a22b-instruct")
    with patch.object(vision.settings, "vision_provider", "openrouter"), \
         patch.object(vision.settings, "openrouter_api_key", "or-test"), \
         patch.object(vision.settings, "offline_mode", False), \
         patch("openai.OpenAI", return_value=fake):
        vision.extract_handwritten(b"img", fields={"unit_price"})
    msgs = fake.chat.completions.create.call_args.kwargs["messages"]
    text = next(b["text"] for b in msgs[1]["content"] if b["type"] == "text")
    assert "unit_price" in text


# --------------------------------------------------------------------------
# Alignment — the regression this change could have introduced
# --------------------------------------------------------------------------

def test_a_short_second_read_does_not_shift_prices_onto_the_wrong_line():
    """THE test. Three lines read; the rung answers about the third only.

    Paired by position, line 3's price would land on line 1. Paired by the
    model's own index, it lands on line 3 and the others keep what they had.
    """
    primary = {
        "header": {}, "freight": None, "grand_total": None,
        "lines": [
            {"index": 0, "ref": _cell("A-1"), "unit_price": _cell(100)},
            {"index": 1, "ref": _cell("B-2"), "unit_price": _cell(200)},
            {"index": 2, "ref": _cell("C-3"), "unit_price": _cell(None, "low")},
        ],
    }
    escalated = {
        "header": {}, "freight": None, "grand_total": None,
        "lines": [{"index": 2, "ref": None, "unit_price": _cell(300)}],
    }
    lines = vision.merge_reads(primary, escalated)["lines"]
    assert [l["ref"]["value"] for l in lines] == ["A-1", "B-2", "C-3"]
    assert [l["unit_price"]["value"] for l in lines] == [100, 200, 300]


def test_a_null_from_the_narrowed_read_never_erases_the_earlier_one():
    primary = {
        "header": {"surgeon": _cell("Montijo"), "hospital": _cell("Enloe")},
        "freight": _cell(50), "grand_total": _cell(5990),
        "lines": [{"index": 0, "ref": _cell("A-1"), "unit_price": _cell(100)}],
    }
    escalated = {
        "header": {"surgeon": _cell(None, "low"), "hospital": _cell("Oroville")},
        "freight": _cell(None, "low"), "grand_total": _cell(None, "low"),
        "lines": [{"index": 0, "ref": _cell(None, "low"),
                   "unit_price": _cell(None, "low")}],
    }
    out = vision.merge_reads(primary, escalated)
    assert out["header"]["surgeon"]["value"] == "Montijo"
    assert out["header"]["hospital"]["value"] == "Oroville"  # it DID read this
    assert out["freight"]["value"] == 50
    assert out["grand_total"]["value"] == 5990
    assert out["lines"][0]["ref"]["value"] == "A-1"
    assert out["lines"][0]["unit_price"]["value"] == 100


def test_reads_with_no_indices_still_merge_by_position():
    """An older read, or a model that dropped the key, behaves as before."""
    primary = {"header": {}, "lines": [
        {"ref": _cell("A-1")}, {"ref": _cell("B-2")}]}
    escalated = {"header": {}, "lines": [
        {"ref": _cell(None, "low")}, {"ref": _cell("B-two")}]}
    lines = vision.merge_reads(primary, escalated)["lines"]
    assert [l["ref"]["value"] for l in lines] == ["A-1", "B-two"]


def test_duplicate_indices_fall_back_to_position_rather_than_dropping_a_line():
    """A model that numbers two rows the same must not lose one in a dict."""
    primary = {"header": {}, "lines": [
        {"index": 0, "ref": _cell("A-1")},
        {"index": 0, "ref": _cell("B-2")},
        {"index": 0, "ref": _cell("C-3")}]}
    escalated = {"header": {}, "lines": []}
    lines = vision.merge_reads(primary, escalated)["lines"]
    assert [l["ref"]["value"] for l in lines] == ["A-1", "B-2", "C-3"]


def test_non_overlapping_indices_fall_back_to_position_and_say_so(caplog):
    import logging

    primary = {"header": {}, "lines": [{"index": 0, "ref": _cell("A-1")}]}
    escalated = {"header": {}, "lines": [{"index": 9, "ref": _cell("A-one")}]}
    with caplog.at_level(logging.WARNING, logger="pipeline.vision"):
        lines = vision.merge_reads(primary, escalated)["lines"]
    assert len(lines) == 1, "two reads of a one-line ticket are one line"
    assert lines[0]["ref"]["value"] == "A-one"
    assert any("do not overlap" in r.getMessage() for r in caplog.records)


def test_a_line_only_the_second_read_saw_is_kept():
    """Escalation finding a line the primary missed is the point of it."""
    primary = {"header": {}, "lines": [{"index": 0, "ref": _cell("A-1")}]}
    escalated = {"header": {}, "lines": [
        {"index": 0, "ref": _cell(None, "low")},
        {"index": 1, "ref": _cell("B-2")}]}
    lines = vision.merge_reads(primary, escalated)["lines"]
    assert [l["ref"]["value"] for l in lines] == ["A-1", "B-2"]


def test_a_string_index_is_tolerated():
    """Models return "0" as often as 0."""
    primary = {"header": {}, "lines": [
        {"index": "0", "ref": _cell("A-1"), "unit_price": _cell(None, "low")},
        {"index": "1", "ref": _cell("B-2"), "unit_price": _cell(None, "low")}]}
    escalated = {"header": {}, "lines": [{"index": "1", "unit_price": _cell(7)}]}
    lines = vision.merge_reads(primary, escalated)["lines"]
    assert [l["unit_price"]["value"] for l in lines] == [None, 7]
