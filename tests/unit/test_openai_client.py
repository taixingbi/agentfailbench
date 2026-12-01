import httpx
import pytest
import respx

from multiagentfailbench.models.client import ChatMessage, SamplingConfig
from multiagentfailbench.models.errors import ModelError
from multiagentfailbench.models.openai_compat import OpenAICompatClient

BASE = "http://vllm.test/v1"
URL = BASE + "/chat/completions"
MSGS = [ChatMessage(role="user", content="hi")]
SAMPLING = SamplingConfig(temperature=0.0, max_tokens=8, seed=7)


def _ok(content="hello", usage=True, finish="stop"):
    body = {"model": "m", "choices": [{"message": {"content": content}, "finish_reason": finish}]}
    if usage:
        body["usage"] = {"prompt_tokens": 5, "completion_tokens": 2}
    return httpx.Response(200, json=body)


def _client(retries=0):
    return OpenAICompatClient(base_url=BASE, model_id="m", timeout_s=1, transport_retries=retries)


@respx.mock
async def test_success_parses_usage_and_sends_seed():
    route = respx.post(URL).mock(return_value=_ok())
    r = await _client().generate(MSGS, SAMPLING, "rid")
    assert r.text == "hello" and r.finish_reason == "stop"
    assert r.usage.source == "server_reported" and r.usage.input_tokens == 5
    assert r.transport_attempts == 1
    sent = route.calls[0].request
    assert b'"seed":7' in sent.content.replace(b" ", b"")
    assert sent.headers["X-Request-Id"] == "rid"


@respx.mock
async def test_missing_usage_is_unavailable_not_estimated():
    respx.post(URL).mock(return_value=_ok(usage=False))
    r = await _client().generate(MSGS, SAMPLING, "rid")
    assert r.usage.source == "unavailable" and r.usage.input_tokens is None


@respx.mock
async def test_length_finish_reason_is_preserved():
    respx.post(URL).mock(return_value=_ok(finish="length"))
    assert (await _client().generate(MSGS, SAMPLING, "rid")).finish_reason == "length"


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (httpx.Response(500, text="boom"), "http_5xx"),
        (httpx.Response(404, text="no such model"), "http_4xx"),
        (httpx.Response(400, text="This model's maximum context length is 8192"), "context_length"),
        (httpx.Response(200, text="not json"), "malformed_response"),
        (httpx.Response(200, json={"choices": []}), "malformed_response"),
        (httpx.Response(200, json={"choices": [{"message": {}}]}), "malformed_response"),
        (_ok(content="   "), "empty_output"),
    ],
)
@respx.mock
async def test_error_classification(response, kind):
    respx.post(URL).mock(return_value=response)
    with pytest.raises(ModelError) as ei:
        await _client().generate(MSGS, SAMPLING, "rid")
    assert ei.value.kind == kind and ei.value.request_id == "rid"


@respx.mock
async def test_timeout_and_connection_errors():
    respx.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ModelError) as ei:
        await _client(retries=3).generate(MSGS, SAMPLING, "rid")
    assert ei.value.kind == "timeout" and ei.value.attempts == 1  # timeouts are never retried

    respx.post(URL).mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(ModelError) as ei:
        await _client().generate(MSGS, SAMPLING, "rid")
    assert ei.value.kind == "connection"


@respx.mock
async def test_transport_retries_only_when_enabled_and_counted():
    respx.post(URL).mock(side_effect=[httpx.Response(503), _ok()])
    r = await _client(retries=1).generate(MSGS, SAMPLING, "rid")
    assert r.transport_attempts == 2

    respx.post(URL).mock(side_effect=[httpx.Response(503), _ok()])
    with pytest.raises(ModelError) as ei:
        await _client(retries=0).generate(MSGS, SAMPLING, "rid")
    assert ei.value.attempts == 1


@respx.mock
async def test_4xx_is_not_retried():
    route = respx.post(URL).mock(return_value=httpx.Response(422, text="bad"))
    with pytest.raises(ModelError):
        await _client(retries=3).generate(MSGS, SAMPLING, "rid")
    assert route.call_count == 1


@respx.mock
async def test_vllm_sampling_extensions_sent_only_when_set():
    # D-031: unset top_k / repetition_penalty must not be sent (server defaults then apply, and
    # configs must pin them explicitly); set values are sent verbatim.
    route = respx.post(URL).mock(return_value=_ok())
    await _client().generate(MSGS, SAMPLING, "rid")
    sent = route.calls[0].request.content.replace(b" ", b"")
    assert b'"top_k"' not in sent and b'"repetition_penalty"' not in sent
    pinned = SAMPLING.model_copy(update={"top_k": 20, "repetition_penalty": 1.05})
    await _client().generate(MSGS, pinned, "rid")
    sent = route.calls[1].request.content.replace(b" ", b"")
    assert b'"top_k":20' in sent and b'"repetition_penalty":1.05' in sent
