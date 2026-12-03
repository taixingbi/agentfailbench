"""Offline tests for the P12 Bedrock Converse adapter (fake boto client; no network)."""

import asyncio
import json

import pytest

botocore = pytest.importorskip("botocore")
from botocore.exceptions import ClientError, ReadTimeoutError  # noqa: E402

from multiagentfailbench.models.bedrock_client import (  # noqa: E402
    BedrockConverseClient,
    BudgetExceeded,
    CostLedger,
    Pricing,
)
from multiagentfailbench.models.client import ChatMessage, SamplingConfig  # noqa: E402
from multiagentfailbench.models.errors import ModelError  # noqa: E402

PRICE = Pricing(input_per_m=1.0, output_per_m=2.0, status="verified_page")
MSGS = [ChatMessage(role="system", content="judge"), ChatMessage(role="user", content="TASK: 1+1")]
SAMP = SamplingConfig(temperature=0.0, max_tokens=100)


def ok_resp(text='{"selection": "1"}', reasoning=None, usage=(50, 10)):
    blocks = []
    if reasoning is not None:
        blocks.append({"reasoningContent": {"reasoningText": {"text": reasoning}}})
    if text is not None:
        blocks.append({"text": text})
    r = {
        "output": {"message": {"role": "assistant", "content": blocks}},
        "stopReason": "end_turn",
        "metrics": {"latencyMs": 123},
        "ResponseMetadata": {"RequestId": "aws-req-1", "HTTPStatusCode": 200},
    }
    if usage is not None:
        r["usage"] = {"inputTokens": usage[0], "outputTokens": usage[1]}
    return r


def client_error(code, status=400, msg="x"):
    return ClientError(
        {"Error": {"Code": code, "Message": msg}, "ResponseMetadata": {"HTTPStatusCode": status}},
        "Converse",
    )


class FakeBoto:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def converse(self, **req):
        self.requests.append(req)
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


async def _nosleep(_s):
    return None


def make(tmp_path, outcomes, ceiling=10.0, max_calls=100, **kw):
    ledger = CostLedger(tmp_path / "ledger.jsonl", ceiling_usd=ceiling, max_calls=max_calls)
    fake = FakeBoto(outcomes)
    c = BedrockConverseClient(
        "m.test", pricing=PRICE, ledger=ledger, boto_client=fake, sleep=_nosleep, **kw
    )
    return c, fake, ledger


def run(c):
    return asyncio.run(c.generate(MSGS, SAMP, "rid-1"))


def ledger_rows(ledger):
    return [json.loads(x) for x in ledger.path.read_text().splitlines()]


def test_request_mapping_system_and_params(tmp_path):
    c, fake, _ = make(tmp_path, [ok_resp()])
    run(c)
    req = fake.requests[0]
    assert req["system"] == [{"text": "judge"}]
    assert req["messages"] == [{"role": "user", "content": [{"text": "TASK: 1+1"}]}]
    assert req["inferenceConfig"] == {"maxTokens": 100, "temperature": 0.0}
    assert "topP" not in req["inferenceConfig"]


def test_success_usage_cost_and_request_id(tmp_path):
    c, _, ledger = make(tmp_path, [ok_resp(usage=(1000, 500))])
    r = run(c)
    assert r.usage.source == "server_reported" and r.usage.input_tokens == 1000
    assert r.raw["aws_request_id"] == "aws-req-1"
    rows = ledger_rows(ledger)
    assert len(rows) == 1 and rows[0]["ok"] is True
    assert rows[0]["charged_usd"] == pytest.approx(1000 / 1e6 + 2 * 500 / 1e6)


def test_reasoning_separated_from_answer(tmp_path):
    c, _, _ = make(tmp_path, [ok_resp(text='{"selection": "2"}', reasoning="selection 1 maybe")])
    r = run(c)
    assert r.text == '{"selection": "2"}'
    assert r.raw["reasoning_blocks"] == 1 and r.raw["reasoning_chars"] > 0


def test_reasoning_only_is_empty_output_and_charged(tmp_path):
    c, _, ledger = make(tmp_path, [ok_resp(text=None, reasoning="thinking...")])
    with pytest.raises(ModelError) as ei:
        run(c)
    assert ei.value.kind == "empty_output"
    rows = ledger_rows(ledger)
    assert rows[0]["ok"] is False and rows[0]["charged_usd"] > 0


def test_throttling_retried_all_attempts_recorded(tmp_path):
    c, fake, ledger = make(
        tmp_path, [client_error("ThrottlingException", 429), ok_resp()], max_retries=2
    )
    r = run(c)
    assert r.transport_attempts == 2 and len(fake.requests) == 2
    rows = ledger_rows(ledger)
    assert [x["ok"] for x in rows] == [False, True]
    assert rows[0]["error_code"] == "ThrottlingException"
    assert rows[0]["charged_usd"] == rows[0]["reserved_usd"]  # failed attempt charged worst case


def test_retries_bounded(tmp_path):
    errs = [client_error("ThrottlingException", 429)] * 3
    c, fake, ledger = make(tmp_path, errs, max_retries=2)
    with pytest.raises(ModelError):
        run(c)
    assert len(fake.requests) == 3 and ledger.calls == 3


def test_access_denied_not_retried(tmp_path):
    c, fake, _ = make(tmp_path, [client_error("AccessDeniedException", 403)])
    with pytest.raises(ModelError) as ei:
        run(c)
    assert ei.value.kind == "http_4xx" and len(fake.requests) == 1


def test_timeout_not_retried(tmp_path):
    c, fake, _ = make(tmp_path, [ReadTimeoutError(endpoint_url="u")])
    with pytest.raises(ModelError) as ei:
        run(c)
    assert ei.value.kind == "timeout" and len(fake.requests) == 1


def test_context_length_classified(tmp_path):
    c, _, _ = make(tmp_path, [client_error("ValidationException", 400, "Input is too long")])
    with pytest.raises(ModelError) as ei:
        run(c)
    assert ei.value.kind == "context_length"


def test_budget_fail_closed_before_send(tmp_path):
    c, fake, ledger = make(tmp_path, [ok_resp()], ceiling=1e-6)
    with pytest.raises(BudgetExceeded):
        run(c)
    assert fake.requests == [] and ledger.calls == 0


def test_call_ceiling(tmp_path):
    c, fake, _ = make(tmp_path, [ok_resp(), ok_resp()], max_calls=1)
    run(c)
    with pytest.raises(BudgetExceeded):
        run(c)
    assert len(fake.requests) == 1


def test_ledger_resume_replays_spend(tmp_path):
    c, _, ledger = make(tmp_path, [ok_resp(usage=(1000, 1000))])
    run(c)
    again = CostLedger(ledger.path, ceiling_usd=10.0, max_calls=100)
    assert again.calls == 1 and again.spent_usd == pytest.approx(ledger.spent_usd)


def test_missing_usage_marked_unavailable_and_charged_worst_case(tmp_path):
    c, _, ledger = make(tmp_path, [ok_resp(usage=None)])
    r = run(c)
    assert r.usage.source == "unavailable"
    row = ledger_rows(ledger)[0]
    assert row["charged_usd"] == row["reserved_usd"]
