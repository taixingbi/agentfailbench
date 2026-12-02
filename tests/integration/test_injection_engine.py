"""P4 injection engine on the mock backend over a fixture source namespace (offline)."""

import asyncio
import json

import yaml

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments import runner
from multiagentfailbench.experiments.injection import (
    FORBIDDEN_IN_CONTEXT,
    audit_injection,
    load_injection,
    run_injection,
)
from multiagentfailbench.tracing.reader import read_trace

from ..conftest import CANARIES, SMOKE_CONFIG


def _setup(tmp_path):
    data = yaml.safe_load(SMOKE_CONFIG.read_text())
    data["output_root"] = str(tmp_path / "out")
    sp = tmp_path / "smoke.yaml"
    sp.write_text(yaml.safe_dump(data))
    src = load_experiment(sp)
    asyncio.run(runner.run_experiment(src))
    ids = sorted(t.task_id for t in src.tasks)
    sub = tmp_path / "subset.json"
    sub.write_text(json.dumps({"kind": "task_subsets", "subsets": {"dev": ids}}))
    cfg = {
        "name": "inj_test",
        "protocol_version": "p4-fault-protocol-v1",
        "source": {
            "config": str(sp),
            "config_hash": src.config_hash,
            "condition": "b3_planner_executor_verifier",
            "repetition": 0,
        },
        "tasks": {"subset_manifest": str(sub), "subset": "dev"},
        "base_seed": 7,
        "output_root": str(tmp_path / "inj"),
    }
    ip = tmp_path / "inj.yaml"
    ip.write_text(yaml.safe_dump(cfg))
    return ip, src, len(ids)


def test_plan_execute_audit_resume(tmp_path):
    ip, _src, n = _setup(tmp_path)
    inj, s, model = load_injection(ip)
    dry = asyncio.run(run_injection(inj, s, model, dry=True))
    assert dry["sources"] == n and dry["planned_branches"] == n * 2 * 6
    assert dry["context"]["feasible"]

    clients = []

    def factory(m):
        c = runner.build_client(m)
        clients.append(c)
        return c

    out = asyncio.run(run_injection(inj, s, model, client_factory=factory))
    assert out["executed"] == out["executable"] > 0 and out["remaining"] == 0
    rep = audit_injection(inj, s)
    assert rep["ok"], rep["errors"]
    assert rep["deterministic_replan"] and rep["lineage_ok"] == out["executable"]
    assert rep["label_hits"] == 0

    # agents never see labels, references or branch ids
    sent = "\n".join(m.content for _, msgs in clients[0].requests for m in msgs)
    for s_ in (*FORBIDDEN_IN_CONTEXT, *CANARIES, "ref_fixture_"):
        assert s_ not in sent

    # identity branches deliver the original message unchanged; injected ones a derived child
    man = json.loads((inj.namespace_dir / "injection_manifest.json").read_text())
    for b in man["branches"]:
        if b["status"] != "executable":
            assert b["delivered_content"] is None
            continue
        tr = read_trace(inj.namespace_dir / "traces" / f"{b['branch_id']}.jsonl")
        fi = tr.of_type("fault_injected")
        if b["kind"] == "identity":
            assert not fi
        else:
            assert fi[0].payload["original_hash"] == b["injection"]["original_hash"]
            assert fi[0].payload["delivered_hash"] == b["injection"]["mutated_hash"]
            assert fi[0].agent_role == "orchestrator"

    # resume executes nothing
    again = asyncio.run(run_injection(inj, s, model))
    assert again["executed"] == 0


def test_audit_detects_a_modified_source_trace(tmp_path):
    ip, _src, _ = _setup(tmp_path)
    inj, s, model = load_injection(ip)
    asyncio.run(run_injection(inj, s, model, dry=True))
    victim = next((s.namespace_dir / "traces").glob("*.jsonl"))
    victim.write_text(victim.read_text() + "\n")
    rep = audit_injection(inj, s)
    assert not rep["ok"]


def test_pinned_source_hash_is_enforced(tmp_path):
    ip, _, _ = _setup(tmp_path)
    cfg = yaml.safe_load(ip.read_text())
    cfg["source"]["config_hash"] = "sha256:" + "0" * 64
    ip.write_text(yaml.safe_dump(cfg))
    import pytest

    from multiagentfailbench.experiments.runner import ExperimentError

    with pytest.raises(ExperimentError):
        load_injection(ip)
