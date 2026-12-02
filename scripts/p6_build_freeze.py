"""P6-B05: build the frozen main-study package deterministically (no model calls, no timestamps).

Writes:
- data/manifests/main_study_v1.json: the frozen study manifest;
- data/manifests/main_study_v1_historical_digests.json: per-namespace digests of all
  pre-P6 results (every file except audit_report.json, which audits rewrite);
- data/manifests/main_study_v1.sha256: sha256 of every package file (`sha256sum -c` format).

Re-running on an unchanged tree reproduces all three files byte-identically
(checked by scripts/p6_validate_freeze.py).

    uv run python scripts/p6_build_freeze.py [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.injection_v2 import default_cells, load_injection_v2

MANIFEST = Path("data/manifests/main_study_v1.json")
DIGESTS = Path("data/manifests/main_study_v1_historical_digests.json")
SUMS = Path("data/manifests/main_study_v1.sha256")
SOURCES = Path("configs/experiments/main_study_v1_sources.yaml")
INJECTION = Path("configs/injection/main_study_v1.yaml")
PLAN = Path("configs/analysis/main_study_v1_analysis_plan.json")
POWER = Path("results/tables/p6/p6_power.json")

PACKAGE_FILES = [
    "configs/experiments/main_study_v1_sources.yaml",
    "configs/injection/main_study_v1.yaml",
    "configs/analysis/main_study_v1_analysis_plan.json",
    "configs/models/qwen2.5-7b-vllm-node1-e0.yaml",
    "configs/datasets/gsm8k.yaml",
    "configs/datasets/hotpotqa.yaml",
    "data/manifests/main_study_v1_task_subset.json",
    "data/manifests/main_candidate_manifest.json",
    "data/manifests/main_study_v1_historical_digests.json",
    "data/manifests/main_study_v1.json",
    "data/main/tasks.jsonl",
    "data/main/references.jsonl",
    "docs/p6_preregistration.md",
    "docs/p6_power_analysis.md",
    "docs/p5_fault_protocol_v2.md",
    "docs/p4_fault_protocol.md",
    "docs/evaluator_protocol.md",
    "src/multiagentfailbench/experiments/confirmatory.py",
    "src/multiagentfailbench/experiments/injection_v2.py",
    "src/multiagentfailbench/experiments/injection.py",
    "src/multiagentfailbench/experiments/runner.py",
    "src/multiagentfailbench/injection/operators.py",
    "src/multiagentfailbench/evaluators/fault_validation.py",
    "src/multiagentfailbench/evaluators/propagation.py",
    "src/multiagentfailbench/evaluators/math.py",
    "src/multiagentfailbench/evaluators/qa.py",
    "src/multiagentfailbench/evaluators/answer_keys.py",
    "src/multiagentfailbench/agents/prompts/planner_v1.txt",
    "src/multiagentfailbench/agents/prompts/executor_v1.txt",
    "src/multiagentfailbench/agents/prompts/verifier_v1.txt",
    "src/multiagentfailbench/agents/prompts/answer_formats_v1.json",
    "scripts/p5_analysis.py",
    "scripts/p6_confirmatory_analysis.py",
    "scripts/p6_power.py",
    "scripts/p6_build_freeze.py",
    "scripts/p6_validate_freeze.py",
    "results/tables/p6/p6_power.json",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def historical_digests() -> dict:
    out = {}
    for ns in sorted(p for p in Path("results/raw").glob("*/*") if p.is_dir()):
        lines = []
        n = 0
        for f in sorted(ns.rglob("*")):
            if f.is_file() and f.name != "audit_report.json":
                lines.append(f"{sha(f)}  {f.relative_to(ns).as_posix()}")
                n += 1
        out[ns.relative_to("results/raw").as_posix()] = {
            "files": n,
            "digest": "sha256:" + hashlib.sha256("\n".join(lines).encode()).hexdigest(),
        }
    return {
        "kind": "historical_namespace_digests",
        "frozen_at": "P6-B05 (2026-12-02)",
        "rule": "sha256 over sorted '<sha256>  <relative path>' lines of every file in the "
        "namespace except audit_report.json (rewritten by audits; its content is compared "
        "separately)",
        "namespaces": out,
    }


def build_manifest() -> dict:
    src = load_experiment(SOURCES)
    inj, _, _ = load_injection_v2(INJECTION)
    inj_mock, _, _ = load_injection_v2(INJECTION, "mock")
    plan = json.loads(PLAN.read_text())
    power = json.loads(POWER.read_text())
    res = power["resources"]
    r = src.resolved
    model = r["model"]
    cand = json.loads(Path("data/manifests/main_candidate_manifest.json").read_text())
    return {
        "kind": "main_study_frozen",
        "manifest_version": "1.0",
        "study_id": "main-study-v1",
        "status": (
            "FROZEN at P6-B05 (2026-12-02). Local preregistration only (not externally "
            "deposited). Freezing does NOT authorize execution: real backends need a separate "
            "hash-bound approval record (D-049); none exists at freeze time."
        ),
        "preregistration": "docs/p6_preregistration.md",
        "supersedes_candidate": {
            "manifest": "data/manifests/main_study_candidate_v2.json",
            "note": "preserved unchanged; status CANDIDATE",
        },
        "git_base_commit": "def7d46 (tag p5-g5-pass); freeze commit = tag p6-g6-pass",
        "configs": {
            "sources": {"path": str(SOURCES), "config_hash": src.config_hash},
            "injection": {
                "path": str(INJECTION),
                "config_hash": inj.config_hash,
                "config_hash_mock": inj_mock.config_hash,
                "protocol_version": inj.config.protocol_version,
            },
            "analysis_plan": {"path": str(PLAN), "plan_id": plan["plan_id"]},
            "execution_approval": {
                "required": True,
                "mechanism": "experiments/runner.py::require_execution_approval (D-049)",
                "records": [
                    f"approvals/execution/{src.config.name}_{src.config_hash[7:19]}.json",
                    f"approvals/execution/{inj.config.name}_{inj.config_hash[7:19]}.json",
                ],
                "present_at_freeze": False,
                "independent_of_draft_flag": True,
            },
        },
        "tasks": {
            "subset_manifest": "data/manifests/main_study_v1_task_subset.json",
            "subset": "fault_core",
            "n_tasks": len(src.tasks),
            "per_domain": {d: sum(1 for t in src.tasks if t.domain == d) for d in ("math", "qa")},
            "task_ids": sorted(t.task_id for t in src.tasks),
            "selection": cand["sampling"],
            "model_outcomes_inspected": False,
            "tasks_sha256": r["tasks_sha256"],
            "references_sha256": r["references_sha256"],
            "subset_sha256": r["task_subset"]["manifest_sha256"],
        },
        "datasets": {
            d: {
                k: cand["datasets"][d][k]
                for k in (
                    "source",
                    "revision",
                    "raw_sha256",
                    "normalized_tasks_sha256",
                    "normalized_references_sha256",
                    "license",
                    "adapter_version",
                )
            }
            for d in ("gsm8k", "hotpotqa")
        },
        "model": {
            "config": str(src.config.model),
            "model_id": model["model_id"],
            "model_revision": model["model_revision"],
            "tokenizer_revision": model["tokenizer_revision"],
            "precision": model["precision"],
            "serving": model["serving"],
            "endpoint": "env only (base_url_env); never recorded",
        },
        "prompts": {"set": r["prompt_set"], "hashes": r["prompts"]},
        "output_policy": src.config.output_policy,
        "sampling": src.config.sampling.model_dump(mode="json", exclude_none=True),
        "limits": src.config.limits.model_dump(mode="json"),
        "max_concurrency": src.config.max_concurrency,
        "workflow": "b3_planner_executor_verifier",
        "repetitions": {"source_reps": src.config.repetitions, "branches_per_source_cell": 1},
        "context_visibility": {
            "full": "primary; all agents see the full task",
            "restricted": "mechanism-testing intervention: executor TASK section = question "
            "view (protocol v2 §2); L1 only, for identity, P0a and F1",
        },
        "conditions": [c.model_dump(mode="json") for c in default_cells()],
        "fault_operators": {
            "protocol": "p5-fault-protocol-v2 (inherits p4-fault-protocol-v1 §1-§8)",
            "F1": "information loss; L1 facts (S1 1 / S2 2 eligible facts); L2 intermediate+"
            "reasoning (S1 1 entry / S2 all)",
            "F2": "factual corruption; L1 facts (+subtasks, assumptions), S1 1 / S2 2 units; "
            "L2 S1 one non-answer unit in intermediate/reasoning, S2 the answer",
            "max_candidates": inj.config.max_candidates,
            "base_seed": inj.config.base_seed,
        },
        "placebo": {
            "P0a": "two spaces after .,;:",
            "P0b": "one trailing space per eligible string",
            "P0c": "one extra space at a seeded word boundary",
            "eligible": "all string fields except the candidate answer",
            "validity": "equal after whitespace collapse; hash differs",
        },
        "applicability": {
            "rule": "structural (units for severity) + reference-based semantic validator "
            "(protocol v2 §3, v1 §3); restricted F1 also requires the unit to be absent "
            "from the question view; decided at plan time, never on outcomes",
            "planned_non_applicable": [
                "HumanEval: every cell",
                "F2 x restricted context",
                "any L2 restricted cell",
                "F3-F5, S3, paraphrase placebo",
            ],
        },
        "hypotheses": {
            "primary": plan["primary_hypotheses"],
            "secondary": plan["secondary"],
        },
        "primary_estimand": "task mean of (placebo-arm success - fault success); clean-vs-fault "
        "and clean-vs-placebo reported separately, never subtracted",
        "statistics": plan["statistics"],
        "exclusion_rules": [
            "source runs not reaching the edge -> branches not applicable (recorded)",
            "infrastructure failures -> resume / reevaluate; never scored as task failures",
            "unscored fault branches excluded from primary pairs; counted; bound if > 2%",
            "no exclusion based on any branch outcome; no post-selection task exclusion",
        ],
        "resource_budget": {
            "source_runs": res["source_runs"]["runs"],
            "source_calls_max": res["source_runs"]["calls_max"],
            "branches_nominal": res["branches"]["nominal_branches"],
            "branches_expected": res["branches"]["expected_branches"],
            "branch_calls_expected": res["branches"]["expected_calls"],
            "calls_expected_total": res["totals"]["expected_calls"],
            "calls_hard_ceiling": res["totals"]["hard_ceiling_calls"],
            "input_tokens_M_expected": res["totals"]["expected_input_tokens_M"],
            "output_tokens_M_expected": res["totals"]["expected_output_tokens_M"],
            "gpu_wall_min": [
                res["gpu_wall_clock_min"]["total_low"],
                res["gpu_wall_clock_min"]["total_high"],
            ],
            "storage_GB": res["storage_GB"],
        },
        "stop_conditions": [
            "traffic monitor start-up not confirmed or unexplained requests",
            "invalid structured output > 5% of calls in a session",
            "any audit failure (lineage, label leakage, reference canary, source immutability)",
            "plan-time: dry-run branch calls > 19,959 (1.25 x 15,967) or total > 21,000",
            "run-time: recorded calls exceed the dry-run prediction",
            "serving/model/sampling change detected at preflight",
            "no interim efficacy analysis; no stopping for effect size",
        ],
        "analysis_scripts": [
            "scripts/p5_analysis.py (record extractor)",
            "scripts/p6_confirmatory_analysis.py",
            "src/multiagentfailbench/experiments/confirmatory.py",
        ],
        "historical_digests": str(DIGESTS),
    }


def dump(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def build() -> dict[Path, str]:
    out = {DIGESTS: dump(historical_digests()), MANIFEST: dump(build_manifest())}
    return out


def sums_text() -> str:
    lines = [f"{sha(Path(p))}  {p}" for p in PACKAGE_FILES]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify instead of writing")
    a = ap.parse_args()
    built = build()
    if a.check:
        bad = [str(p) for p, txt in built.items() if p.read_text() != txt]
        if SUMS.read_text() != sums_text():
            bad.append(str(SUMS))
        print(json.dumps({"reproducible": not bad, "mismatched": bad}))
        sys.exit(1 if bad else 0)
    for p, txt in built.items():
        p.write_text(txt)
    SUMS.write_text(sums_text())
    print(f"wrote {MANIFEST}, {DIGESTS}, {SUMS} ({len(PACKAGE_FILES)} files)")


if __name__ == "__main__":
    main()
