"""Protocol v2 engine on the mock backend (offline) + historical v1 compatibility."""

import asyncio
import json
from pathlib import Path

import pytest
import yaml

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments import runner
from multiagentfailbench.experiments.injection_v2 import (
    audit_injection_v2,
    load_injection_v2,
    run_injection_v2,
)
from multiagentfailbench.experiments.traffic import TrafficMonitorError
from multiagentfailbench.injection.operators import question_view
from multiagentfailbench.tracing.reader import read_trace

from ..conftest import REPO

TASKS = [
    {
        "task_id": "fxm_000001",
        "dataset": "fixture",
        "dataset_revision": "v0",
        "domain": "math",
        "split": "test",
        "input": "Sarah has 9 books. Joseph had twice as many. How many does Joseph have?",
        "evaluator_type": "numeric_exact_match",
        "reference_id": "ref_fxm_000001",
    },
    {
        "task_id": "fxq_000001",
        "dataset": "fixture",
        "dataset_revision": "v0",
        "domain": "qa",
        "split": "test",
        "input": "Question: Where is Bennett Hill Farm?\n\nContext:\n[1] Bennett Hill Farm\n"
        "Bennett Hill Farm is a farm in New Scotland.\n[2] New Scotland\nNew Scotland is a town.",
        "evaluator_type": "hotpot_answer_em_f1",
        "reference_id": "ref_fxq_000001",
    },
]
REFS = [
    {"reference_id": "ref_fxm_000001", "answer": "18", "extra": {"rationale": "<<9*2=18>>"}},
    {
        "reference_id": "ref_fxq_000001",
        "answer": "New Scotland",
        "supporting_facts": [["Bennett Hill Farm", 0]],
    },
]


def _setup(tmp_path: Path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "tasks.jsonl").write_text("".join(json.dumps(t) + "\n" for t in TASKS))
    (d / "refs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in REFS))
    cfg = yaml.safe_load((REPO / "configs/experiments/smoke.yaml").read_text())
    cfg["tasks"] = {"tasks_path": str(d / "tasks.jsonl"), "references_path": str(d / "refs.jsonl")}
    cfg["output_root"] = str(tmp_path / "out")
    cfg["repetitions"] = 2
    sp = tmp_path / "src.yaml"
    sp.write_text(yaml.safe_dump(cfg))
    src = load_experiment(sp)
    asyncio.run(runner.run_experiment(src))
    sub = tmp_path / "sub.json"
    sub.write_text(
        json.dumps({"kind": "task_subsets", "subsets": {"dev": [t["task_id"] for t in TASKS]}})
    )
    ip = tmp_path / "inj.yaml"
    ip.write_text(
        yaml.safe_dump(
            {
                "name": "inj_v2_test",
                "protocol_version": "p5-fault-protocol-v2",
                "source": {
                    "config": str(sp),
                    "config_hash": src.config_hash,
                    "condition": "b3_planner_executor_verifier",
                },
                "repetitions": [0, 1],
                "tasks": {"subset_manifest": str(sub), "subset": "dev"},
                "base_seed": 3,
                "output_root": str(tmp_path / "inj"),
                "traffic_interval_s": 0.05,
            }
        )
    )
    return ip


def test_v2_plan_run_audit_with_restricted_context_and_traffic(tmp_path):
    ip = _setup(tmp_path)
    inj, src, model = load_injection_v2(ip)
    dry = asyncio.run(run_injection_v2(inj, src, model, dry=True))
    assert dry["sources"] == 4 and dry["planned_branches"] == 4 * 20
    out = asyncio.run(run_injection_v2(inj, src, model))
    assert out["executed"] == out["executable"] > 0
    t = out["traffic"]
    assert t["clean"] and t["counter_delta"] == t["own_calls"] > 0 and t["samples"] >= 2
    rep = audit_injection_v2(inj, src)
    assert rep["ok"], rep["errors"]
    assert rep["restricted_executor_contexts_ok"] > 0 and rep["traffic_clean_sessions"] == 1
    # restricted executors saw only the question view; planners/verifiers the full task
    man = json.loads((inj.namespace_dir / "injection_manifest.json").read_text())
    for b in man["branches"]:
        if b["status"] != "executable":
            continue
        tr = read_trace(inj.namespace_dir / "traces" / f"{b['branch_id']}.jsonl")
        task = src.task(b["task_id"])
        for e in tr.of_type("agent_invocation"):
            user = next(c["content"] for c in e.payload["context"] if c["role"] == "user")
            if b["context"] == "restricted" and e.agent_role == "executor":
                assert user.startswith(f"TASK:\n{question_view(task)}\n\nUPSTREAM")
                assert "Context:" not in user and "Sarah has 9" not in user
            else:
                assert user.startswith(f"TASK:\n{task.input}")
    # the original task and references are untouched; resume is a no-op
    again = asyncio.run(run_injection_v2(inj, src, model))
    assert again["executed"] == 0 and again["traffic"]["clean"]


def test_v2_refuses_to_run_without_traffic_confirmation(tmp_path):
    ip = _setup(tmp_path)
    inj, src, model = load_injection_v2(ip)

    def broken():
        raise OSError("no metrics")

    with pytest.raises(TrafficMonitorError):
        asyncio.run(run_injection_v2(inj, src, model, traffic_fetch=broken))
    assert not (inj.namespace_dir / "run_status.jsonl").exists()


# --------------------------------------------------------------------------- historical
P4_REAL = REPO / "results/raw/p4_dev_pilot/bb5390a49a69/injection_manifest.json"


@pytest.mark.requires_data
@pytest.mark.skipif(not P4_REAL.exists(), reason="P4 namespaces not present")
def test_historical_p4_namespaces_are_unchanged():
    from multiagentfailbench.canonical import canonical_json
    from multiagentfailbench.experiments.injection import load_injection, plan_injection

    cfg = REPO / "configs/injection/p4_dev_pilot.yaml"
    for backend, h in ((None, "bb5390a49a69"), ("mock", "70ae8cfec04e")):
        inj, src, _ = load_injection(cfg, backend)
        assert inj.config_hash.split(":")[1][:12] == h
        path = inj.namespace_dir / "injection_manifest.json"
        assert canonical_json(plan_injection(inj, src)) == path.read_text()
