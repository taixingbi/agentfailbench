"""Pipeline checks on the real pinned datasets (skipped if data/raw is absent)."""

import json
from pathlib import Path

import pytest

from multiagentfailbench.agents.base import default_agents
from multiagentfailbench.datasets.prepare import (
    CONTROLLED,
    build_split,
    normalize,
    sample,
)
from multiagentfailbench.datasets.sources import load_source, verify_raw
from multiagentfailbench.evaluators.math import numeric_exact_match
from multiagentfailbench.evaluators.qa import hotpot_answer_em_f1
from multiagentfailbench.schemas import Reference, Task


def _have_data() -> bool:
    try:
        return all(set(verify_raw(load_source(n)).values()) == {"ok"} for n in CONTROLLED)
    except Exception:  # noqa: BLE001 - any problem means "skip", the fetch test covers it
        return False


pytestmark = [
    pytest.mark.requires_data,
    pytest.mark.skipif(not _have_data(), reason="pinned raw datasets not present"),
]


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    root = tmp_path_factory.mktemp("prep")
    reports = {n: normalize(n, out_root=root / "normalized") for n in CONTROLLED}
    manifests = sample(seed=42, out_root=root / "normalized", manifest_dir=root / "manifests")
    return root, reports, manifests


def _read(path: Path, model):
    return [model.model_validate(json.loads(ln)) for ln in path.read_text().splitlines() if ln]


def test_counts_match_pinned_provenance(prepared):
    _, reports, _ = prepared
    assert {n: r["records"] for n, r in reports.items()} == {
        "gsm8k": 1319,
        "humaneval": 164,
        "hotpotqa": 7405,
    }
    assert reports["hotpotqa"]["eligible"] == 7385
    assert reports["hotpotqa"]["exclusions"] == {"input_chars>12000": 20}


def test_normalization_and_manifests_are_reproducible(prepared, tmp_path):
    _, reports, manifests = prepared
    again = normalize("gsm8k", out_root=tmp_path / "n")
    assert again["normalized_tasks_sha256"] == reports["gsm8k"]["normalized_tasks_sha256"]
    # the committed manifests are exactly what the pipeline produces
    for split in ("pilot", "main_candidate"):
        committed = json.loads(Path(f"data/manifests/{split}_manifest.json").read_text())
        assert committed == manifests[split]


def test_pilot_main_disjoint_and_sized(prepared):
    _, _, m = prepared
    for name in CONTROLLED:
        pilot = set(m["pilot"]["datasets"][name]["task_ids"])
        main = set(m["main_candidate"]["datasets"][name]["task_ids"])
        assert (len(pilot), len(main)) == (20, 100)
        assert not pilot & main
    assert (m["pilot"]["total"], m["main_candidate"]["total"]) == (60, 300)
    assert "not frozen" in m["main_candidate"]["status"]


def test_different_seed_changes_selection(prepared, tmp_path):
    root, _, m = prepared
    other = sample(seed=7, out_root=root / "normalized", manifest_dir=tmp_path)
    assert (
        other["pilot"]["datasets"]["gsm8k"]["task_ids"]
        != m["pilot"]["datasets"]["gsm8k"]["task_ids"]
    )


def test_task_ids_are_stable_and_unique(prepared):
    root, _, _ = prepared
    tasks = _read(root / "normalized/gsm8k/tasks.jsonl", Task)
    assert tasks[0].task_id == "gsm8k_test_000000" and tasks[-1].task_id == "gsm8k_test_001318"
    he = _read(root / "normalized/humaneval/tasks.jsonl", Task)
    assert {t.metadata["source_id"] for t in he} == {f"HumanEval/{i}" for i in range(164)}


def test_references_self_evaluate_correctly(prepared):
    root, _, _ = prepared
    for r in _read(root / "normalized/gsm8k/references.jsonl", Reference):
        assert numeric_exact_match(r.answer, r).success, r.reference_id
    for r in _read(root / "normalized/hotpotqa/references.jsonl", Reference)[:2000]:
        assert hotpot_answer_em_f1(r.answer, r).success


def test_hidden_references_never_reach_agent_context(prepared):
    root, _, _ = prepared
    agents = default_agents()
    for name in CONTROLLED:
        tasks = _read(root / f"normalized/{name}/tasks.jsonl", Task)
        refs = {
            r.reference_id: r
            for r in _read(root / f"normalized/{name}/references.jsonl", Reference)
        }
        for t in tasks[:200]:
            r = refs[t.reference_id]
            ctx = " ".join(m.content for a in agents.values() for m in a.build_context(t, []))
            if r.tests:
                assert r.tests not in ctx
                assert r.extra["canonical_solution"].strip() not in ctx
            if "rationale" in r.extra:
                assert r.extra["rationale"] not in ctx
            assert "supporting_facts" not in ctx and r.reference_id not in ctx


def test_build_split_rejects_changed_normalized_data(prepared, monkeypatch):
    root, _, _ = prepared
    path = root / "normalized/gsm8k/tasks.jsonl"
    original = path.read_text()
    path.write_text(original.replace("apples", "pears", 1))
    try:
        with pytest.raises(ValueError, match="checksum"):
            build_split("pilot", out_root=root / "normalized", manifest_dir=root / "manifests")
    finally:
        path.write_text(original)
