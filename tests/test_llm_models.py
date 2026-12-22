"""OPS-298: Sonnet 5.6. Request shape per model, list prices, unknown model fails before a request."""
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from adcreative import llm as L


class Spy:
    def __init__(self):
        self.kw, self.messages = None, self

    def create(self, **kw):
        self.kw = kw
        return NS(usage=NS(input_tokens=1000, output_tokens=2000), stop_reason="end_turn",
                  content=[NS(type="thinking", text=None), NS(type="text", text="done")])


def _llm(tmp_path):
    x = L.LLM.__new__(L.LLM)          # no key, no network: the Messages call is the spy
    x.client, x.scope, x.ledger, x.cap = Spy(), "t", Path(tmp_path) / "l.jsonl", 99
    x.spent, x.tokens, x.calls = 0.0, {"in": 0, "out": 0}, 0
    return x


def test_sonnet_roles_default_to_5_6_and_opus_to_5_6(monkeypatch):
    for k in list(L.os.environ):
        if k.startswith("AC_MODEL_"):
            monkeypatch.delenv(k)
    import importlib
    m = importlib.reload(L)
    assert {m.MODELS[r] for r in ("angles", "copy", "art", "critic")} == {"claude-sonnet-5-6"}
    assert {m.MODELS[r] for r in ("judge", "critic_check", "judge_check")} == {"claude-opus-5-6"}
    assert m.MODELS["parse"] == m.MODELS["repair"] == "claude-haiku-5-5"


def test_sonnet_5_6_asks_for_effort_high_and_keeps_the_headroom(tmp_path):
    x = _llm(tmp_path)
    assert x.text("angles", "s", "u", max_tokens=2000) == "done"      # text by block type
    kw = x.client.kw
    assert kw["model"] == "claude-sonnet-5-6" and kw["max_tokens"] == 2000 + L.THINK_HEADROOM
    assert kw["thinking"] == {"type": "adaptive"} and kw["output_config"] == {"effort": "high"}


def test_opus_and_haiku_and_5_5_are_sent_with_no_extra_fields(tmp_path, monkeypatch):
    x = _llm(tmp_path)
    for role, model in (("judge", "claude-opus-5-6"), ("parse", "claude-haiku-5-5"), ("angles", "claude-sonnet-5-5")):
        monkeypatch.setitem(L.MODELS, role, model)
        x.text(role, "s", "u")
        assert "thinking" not in x.client.kw and "output_config" not in x.client.kw, model


def test_unknown_model_fails_before_any_request(tmp_path, monkeypatch):
    x = _llm(tmp_path)
    monkeypatch.setitem(L.MODELS, "angles", "claude-sonnet-9")
    with pytest.raises(KeyError):
        x.text("angles", "s", "u")
    assert x.client.kw is None


def test_prices_are_list_price():
    assert L.cost_usd("claude-sonnet-5-5", 10**6, 10**6) == L.cost_usd("claude-sonnet-5-6", 10**6, 10**6) == 12.0
    assert L.cost_usd("claude-opus-5-5", 10**6, 10**6) == L.cost_usd("claude-opus-5-6", 10**6, 10**6) == 24.0
    assert L.cost_usd("claude-haiku-5-5", 10**6, 10**6) == 6.0
