"""Trace schema v0.2.0 integrity: per-event hashes, hash chain, parent hashes, run checksums."""

import json

import pytest
import yaml

from multiagentfailbench.canonical import content_hash
from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.audit import audit_namespace
from multiagentfailbench.experiments.runner import load_status, run_experiment
from multiagentfailbench.tracing.reader import TraceIntegrityError, read_trace

from ..conftest import SMOKE_CONFIG, chain, make_ctx


async def _trace(task, sampling, limits, tmp_path):
    ctx = make_ctx(task, sampling, limits)
    await chain("planner", "executor", "verifier").run(ctx)
    path = tmp_path / "t.jsonl"
    ctx.recorder.commit(path)
    return path


def _rewrite(path, i, mutate, rehash=False):
    lines = path.read_text().splitlines()
    ev = json.loads(lines[i])
    mutate(ev)
    if rehash:  # an editor who recomputes this event's own hash
        ev["event_hash"] = content_hash({k: v for k, v in ev.items() if k != "event_hash"})
    lines[i] = json.dumps(ev)
    out = path.with_name("bad.jsonl")
    out.write_text("\n".join(lines) + "\n")
    return out


async def test_new_traces_are_hash_chained(task, sampling, limits, tmp_path):
    tr = read_trace(await _trace(task, sampling, limits, tmp_path))
    assert tr.schema_version == "0.2.0"
    assert tr.events[0].prev_event_hash is None
    for a, b in zip(tr.events, tr.events[1:], strict=False):
        assert b.prev_event_hash == a.event_hash
    assert tr.head_hash == tr.events[-1].event_hash


async def test_unhashed_payload_tampering_is_now_detected(task, sampling, limits, tmp_path):
    """P1 limitation D-011: raw model text was not protected. It is now."""
    path = await _trace(task, sampling, limits, tmp_path)
    i = next(
        n
        for n, ln in enumerate(path.read_text().splitlines())
        if '"event_type":"model_response"' in ln
    )
    bad = _rewrite(path, i, lambda e: e["payload"].update(text="forged"))
    with pytest.raises(TraceIntegrityError, match="event_hash"):
        read_trace(bad)


async def test_rehashed_single_event_breaks_the_chain(task, sampling, limits, tmp_path):
    path = await _trace(task, sampling, limits, tmp_path)
    bad = _rewrite(path, 3, lambda e: e["payload"].update(forged=True), rehash=True)
    with pytest.raises(TraceIntegrityError, match=r"hash chain|parent hash"):
        read_trace(bad)


async def test_deleted_event_is_detected(task, sampling, limits, tmp_path):
    path = await _trace(task, sampling, limits, tmp_path)
    lines = path.read_text().splitlines()
    bad = tmp_path / "bad.jsonl"
    bad.write_text("\n".join(lines[:4] + lines[5:]) + "\n")
    with pytest.raises(TraceIntegrityError):
        read_trace(bad)


def test_v010_traces_remain_readable(tmp_path):
    """Explicit schema versioning: pre-P2 traces load without integrity fields."""
    ev = {
        "schema_version": "0.1.0",
        "run_id": "run_old",
        "task_id": "t",
        "event_id": "run_old.e0000",
        "event_type": "run_start",
        "sequence": 0,
        "timestamp_ns": 1,
        "monotonic_ns": 1,
        "payload": {},
        "config_hash": "sha256:x",
    }
    term = {
        **ev,
        "event_id": "run_old.e0001",
        "event_type": "termination",
        "sequence": 1,
        "parent_event_ids": ["run_old.e0000"],
        "payload": {"reason": "completed"},
    }
    p = tmp_path / "old.jsonl"
    p.write_text(json.dumps(ev) + "\n" + json.dumps(term) + "\n")
    tr = read_trace(p)
    assert tr.schema_version == "0.1.0" and tr.head_hash is None


@pytest.fixture
def exp(tmp_path):
    data = yaml.safe_load(SMOKE_CONFIG.read_text())
    data["output_root"] = str(tmp_path / "out")
    p = tmp_path / "smoke.yaml"
    p.write_text(yaml.safe_dump(data))
    return load_experiment(p)


async def test_run_checksums_and_audit_tamper_detection(exp):
    await run_experiment(exp)
    status = load_status(exp.namespace_dir)
    assert all(r.trace_sha256 and r.trace_head_hash for r in status)
    rep = audit_namespace(exp)
    assert rep["ok"] and rep["trace_schema_versions"] == {"0.2.0": 18}
    assert (exp.namespace_dir / "checksums.sha256").exists()

    # Replace one trace with a different but internally valid trace (fully re-hashed forgery).
    victim = status[0].run_id
    path = exp.namespace_dir / "traces" / f"{victim}.jsonl"
    lines = path.read_text().splitlines()
    ev = json.loads(lines[-1])
    ev["timestamp_ns"] += 1
    ev["event_hash"] = content_hash({k: v for k, v in ev.items() if k != "event_hash"})
    lines[-1] = json.dumps(ev, sort_keys=True, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n")
    rep = audit_namespace(exp)
    assert not rep["ok"]
    joined = " ".join(rep["errors"])
    assert victim in joined and ("checksum" in joined or "head hash" in joined)
