"""P6-B06: independent offline validation of the frozen main-study package (Gate G6 evidence).

No model calls. Writes results/tables/p6/freeze_validation.json.

    uv run python scripts/p6_validate_freeze.py
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

from multiagentfailbench.config import load_experiment, load_subset_ids
from multiagentfailbench.experiments.confirmatory import run_plan
from multiagentfailbench.experiments.injection_v2 import (
    default_cells,
    load_injection_v2,
    run_injection_v2,
)
from multiagentfailbench.experiments.manifest import dry_run_summary
from multiagentfailbench.experiments.runner import (
    APPROVAL_DIR,
    ExperimentError,
    ensure_execution_authorized,
)

OUT = Path("results/tables/p6/freeze_validation.json")
PRESERVED = [
    "data/manifests/main_study_candidate_v2.json",
    "data/manifests/main_candidate_v2_fault_subset.json",
    "configs/experiments/main_candidate_sources.draft.yaml",
    "configs/injection/main_candidate_v2.draft.yaml",
    "configs/injection/p4_dev_pilot.yaml",
    "configs/injection/p5_dev_pilot_v2.yaml",
    "configs/experiments/e0_pilot.yaml",
    "docs/p5_fault_protocol_v2.md",
    "docs/p4_fault_protocol.md",
    "docs/p5_main_study_sizing.md",
    "scripts/p5_analysis.py",
    "scripts/p5_sizing.py",
]
HISTORICAL_HASHES = {
    "configs/experiments/e0_pilot.yaml": (None, "99487b39ef44"),
    "configs/injection/p4_dev_pilot.yaml": ("p4", ("bb5390a49a69", "70ae8cfec04e")),
    "configs/injection/p5_dev_pilot_v2.yaml": ("p5", ("72c4cc3a84ba", "917127dbebd9")),
}


def _builder():
    spec = importlib.util.spec_from_file_location("p6_build_freeze", "scripts/p6_build_freeze.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def git_blob_sha(path: str, rev: str = "p5-g5-pass") -> str | None:
    try:
        data = subprocess.run(
            ["git", "show", f"{rev}:{path}"], capture_output=True, check=True
        ).stdout
    except subprocess.CalledProcessError:
        return None
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    checks: dict[str, bool] = {}
    info: dict = {}
    b = _builder()
    man = json.loads(b.MANIFEST.read_text())

    # 1. Reproducibility of the package and its checksums
    built = b.build()
    checks["manifest_and_digests_rebuild_byte_identical"] = all(
        p.read_text() == txt for p, txt in built.items()
    )
    checks["checksum_file_reproduces"] = b.SUMS.read_text() == b.sums_text()
    bad = []
    for line in b.SUMS.read_text().splitlines():
        h, p = line.split("  ", 1)
        if hashlib.sha256(Path(p).read_bytes()).hexdigest() != h:
            bad.append(p)
    checks["all_package_checksums_verify"] = not bad
    info["package_files"] = len(b.SUMS.read_text().splitlines())

    # 2. Config hashes reproduce and match the manifest
    src = load_experiment(b.SOURCES)
    inj, isrc, model = load_injection_v2(b.INJECTION)
    inj_m, _, _ = load_injection_v2(b.INJECTION, "mock")
    checks["source_hash_matches_manifest"] = (
        src.config_hash == man["configs"]["sources"]["config_hash"]
    )
    checks["injection_hash_matches_manifest"] = (
        inj.config_hash == man["configs"]["injection"]["config_hash"]
        and inj_m.config_hash == man["configs"]["injection"]["config_hash_mock"]
    )
    checks["injection_pins_frozen_source"] = inj.config.source.config_hash == src.config_hash
    info["hashes"] = {
        "sources": src.config_hash,
        "injection": inj.config_hash,
        "injection_mock": inj_m.config_hash,
    }

    # 3. No main-study model outcomes observed
    core = load_subset_ids(Path("data/manifests/main_study_v1_task_subset.json"), "fault_core")
    raw = Path("results/raw")
    main_ns = [
        p.as_posix() for p in raw.glob("*") if p.name.startswith(("main_study", "main_candidate"))
    ]
    checks["no_main_study_namespace"] = not main_ns
    hits = []
    for f in raw.rglob("*.jsonl"):
        if f.name in ("run_status.jsonl",) or f.parent.name == "traces":
            txt = f.read_text(encoding="utf-8", errors="ignore")
            if any(t in txt for t in core):
                hits.append(f.as_posix())
                break
    checks["no_main_task_id_in_any_result_trace_or_status"] = not hits
    checks["no_execution_approval_records"] = not (
        APPROVAL_DIR.exists() and any(APPROVAL_DIR.iterdir())
    )
    info["main_namespaces"] = main_ns

    # 4. Task selection independent of model outcomes
    cand_core = load_subset_ids(
        Path("data/manifests/main_candidate_v2_fault_subset.json"), "fault_core"
    )
    mc = json.loads(Path("data/manifests/main_candidate_manifest.json").read_text())
    main_ids = {t for d in mc["datasets"].values() for t in d["task_ids"]}
    split = json.loads(Path("data/manifests/pilot_prompt_dev_split.json").read_text())["subsets"]
    pilot = set(split["prompt_dev"]) | set(split["heldout_qualification"])
    checks["tasks_equal_p5_candidate_ids"] = core == cand_core
    checks["tasks_subset_of_p2_main_candidate"] = core <= main_ids
    checks["p2_sampling_outcome_independent"] = mc["sampling"]["outcome_independent"] is True
    checks["no_overlap_with_pilot"] = not (core & pilot)
    checks["100_gsm8k_100_hotpotqa"] = man["tasks"]["per_domain"] == {"math": 100, "qa": 100}
    checks["manifest_task_ids_match"] = set(man["tasks"]["task_ids"]) == core

    # 5. Hypotheses explicitly specified
    plan = json.loads(b.PLAN.read_text())
    ph = plan["primary_hypotheses"]
    checks["two_primary_hypotheses_fully_specified"] = len(ph) == 2 and all(
        {"kind", "loc", "ctx", "severities", "placebo_variants"} <= set(h["contrast"])
        and h["direction"].startswith("positive")
        for h in ph
    )
    prereg = Path("docs/p6_preregistration.md").read_text()
    checks["preregistration_sections_present"] = all(
        s in prereg
        for s in (
            "## 5. Primary hypotheses",
            "## 6. Secondary estimands",
            "## 7. Propagation measurement",
            "## 8. Exclusion rules",
            "## 10. Power, resources and stop conditions",
            "## 13. Execution gate",
            "not** been deposited",
        )
    )

    # 6. Applicability criteria frozen
    checks["grid_is_protocol_v2_default"] = inj.config.cells == default_cells()
    checks["protocol_v2_unchanged_since_p5"] = git_blob_sha("docs/p5_fault_protocol_v2.md") == (
        hashlib.sha256(Path("docs/p5_fault_protocol_v2.md").read_bytes()).hexdigest()
    )
    ops = [
        "src/multiagentfailbench/injection/operators.py",
        "src/multiagentfailbench/evaluators/fault_validation.py",
        "src/multiagentfailbench/evaluators/propagation.py",
    ]
    checks["operators_validators_unchanged_since_p5"] = all(
        git_blob_sha(p) == hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in ops
    )

    # 7. Statistical analyses reproducible
    recs = json.loads(Path("results/tables/p5/p5_analysis.json").read_text())["branches"]
    r1, r2 = run_plan(recs, plan), run_plan(recs, plan)
    checks["analysis_deterministic"] = json.dumps(r1, sort_keys=True) == json.dumps(
        r2, sort_keys=True
    )
    stored = json.loads(Path("results/tables/p6/dev_pilot_v2_plan_applied.json").read_text())
    checks["dev_application_reproduces_stored_output"] = stored["primary"] == json.loads(
        json.dumps(r1["primary"])
    ) and stored["secondary"] == json.loads(json.dumps(r1["secondary"]))

    # 8. Resource accounting internally consistent
    pw = json.loads(Path("results/tables/p6/p6_power.json").read_text())["resources"]
    cell_br = sum(c["expected_branches"] for c in pw["per_cell"].values())
    cell_calls = sum(c["expected_calls"] for c in pw["per_cell"].values())
    rb = man["resource_budget"]
    checks["resources_consistent"] = (
        abs(cell_br - pw["branches"]["expected_branches"]) <= 1
        and abs(cell_calls - pw["branches"]["expected_calls"]) <= 1
        and rb["calls_expected_total"]
        == pw["source_runs"]["calls_max"] + pw["branches"]["expected_calls"]
        and rb["calls_hard_ceiling"] == 600 * 3 + 600 * 32
        and pw["branches"]["nominal_branches"] == 600 * len(default_cells())
        and round(1.25 * pw["branches"]["expected_calls"]) < rb["calls_hard_ceiling"]
        and rb["branches_expected"] <= rb["branches_nominal"]
    )
    info["resources"] = rb

    # 9. Historical results unchanged
    dig = json.loads(b.DIGESTS.read_text())["namespaces"]
    now = b.historical_digests()["namespaces"]
    checks["historical_namespaces_match_frozen_digests"] = dig == now
    checks["no_new_namespace_since_freeze"] = set(dig) == set(now)
    hh = {}
    from multiagentfailbench.experiments.injection import load_injection

    for path, (kind, want) in HISTORICAL_HASHES.items():
        if kind is None:
            got = (load_experiment(Path(path)).config_hash[7:19],)
            want = (want,)
        else:
            loader = load_injection if kind == "p4" else load_injection_v2
            got = tuple(loader(Path(path), bk)[0].config_hash[7:19] for bk in (None, "mock"))
        hh[path] = got
        checks[f"historical_hash_{Path(path).stem}"] = tuple(got) == tuple(want)
        for h in got:
            checks[f"historical_hash_{Path(path).stem}"] &= any(raw.glob(f"*/{h}"))
    info["historical_hashes"] = hh
    checks["p5_candidate_and_historical_files_preserved"] = all(
        git_blob_sha(p) == hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in PRESERVED
    )

    # 10. Execution gate separate from the draft flag
    checks["frozen_configs_non_draft"] = not src.config.draft
    checks["frozen_configs_require_approval"] = bool(
        src.config.requires_execution_approval and inj.config.requires_execution_approval
    )
    try:
        ensure_execution_authorized(src)
        checks["real_sources_refused"] = False
    except ExperimentError as e:
        checks["real_sources_refused"] = "D-049" in str(e)
    try:
        asyncio.run(run_injection_v2(inj, isrc, model))
        checks["real_injection_refused"] = False
    except ExperimentError as e:
        checks["real_injection_refused"] = "D-049" in str(e)
    dr = dry_run_summary(src)
    checks["dry_run_600_runs_not_authorized"] = (
        dr["planned_runs"] == 600 and dr["real_model_execution_authorized"] is False
    )
    checks["no_frozen_namespace_created"] = not src.namespace_dir.exists() and not (
        inj.namespace_dir.exists()
    )

    report = {"ok": all(checks.values()), "checks": checks, **info}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps({"ok": report["ok"], "failed": [k for k, v in checks.items() if not v]}))
    print(f"{sum(checks.values())}/{len(checks)} checks passed")


if __name__ == "__main__":
    main()
