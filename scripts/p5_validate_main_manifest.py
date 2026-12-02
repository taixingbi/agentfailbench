"""P5-B05: offline validation + dry run of the candidate main-study manifest (no model calls).

Checks: task scope and isolation (fault_core ⊂ main candidate; no pilot/dev/held-out overlap;
GSM8K+HotpotQA only), draft protection (real backends refused), source dry run, injection config
validity and source-hash pinning, the grid, the planned non-applicable cells, and the expected
budget from pilot applicability. Writes results/tables/p5/main_manifest_validation.json.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from multiagentfailbench.config import load_experiment, load_subset_ids
from multiagentfailbench.experiments.injection_v2 import (
    default_cells,
    load_injection_v2,
    run_injection_v2,
)
from multiagentfailbench.experiments.manifest import dry_run_summary
from multiagentfailbench.experiments.runner import ExperimentError

SPEC = Path("data/manifests/main_study_candidate_v2.json")


def main() -> None:
    spec = json.loads(SPEC.read_text())
    checks: dict[str, bool] = {}
    info: dict = {}
    core = load_subset_ids(Path("data/manifests/main_candidate_v2_fault_subset.json"), "fault_core")
    main_cand = json.loads(Path("data/manifests/main_candidate_manifest.json").read_text())
    main_ids = {t for d in main_cand["datasets"].values() for t in d["task_ids"]}
    split = json.loads(Path("data/manifests/pilot_prompt_dev_split.json").read_text())["subsets"]
    pilot_ids = set(split["prompt_dev"]) | set(split["heldout_qualification"])
    checks["fault_core_is_200"] = len(core) == 200
    checks["fault_core_subset_of_main_candidate"] = core <= main_ids
    checks["no_overlap_with_pilot_dev_or_heldout"] = not (core & pilot_ids)
    checks["only_gsm8k_and_hotpotqa"] = all(t.startswith(("gsm8k_", "hotpotqa_")) for t in core)

    src = load_experiment(Path(spec["configs"]["sources"]))
    checks["sources_config_is_draft"] = bool(src.config.draft)
    checks["sources_tasks_equal_fault_core"] = {t.task_id for t in src.tasks} == core
    checks["sources_domains"] = {t.domain for t in src.tasks} == {"math", "qa"}
    dr = dry_run_summary(src)
    info["sources_dry_run"] = dr
    checks["sources_600_runs"] = dr.get("planned_runs") == 600

    inj, isrc, model = load_injection_v2(Path(spec["configs"]["injection"]))
    checks["injection_pins_source_hash"] = inj.config.source.config_hash == src.config_hash
    checks["injection_grid_is_v2_default"] = inj.config.cells == default_cells()
    checks["injection_domains"] = set(inj.config.domains) == {"math", "qa"}
    checks["injection_reps"] = inj.config.repetitions == (0, 1, 2)
    try:
        asyncio.run(run_injection_v2(inj, isrc, model))
        checks["real_backend_refused"] = False
    except ExperimentError as e:
        checks["real_backend_refused"] = "draft" in str(e)
    checks["no_source_namespace_created"] = not src.namespace_dir.exists()
    checks["no_injection_namespace_created"] = not inj.namespace_dir.exists()

    cells = default_cells()
    nominal = 600 * len(cells)
    pilot = json.loads(Path("results/tables/p5/p5_analysis.json").read_text())
    pilot_branches = pilot["resources"]["branches"]
    expected = round(600 * pilot_branches / 36)
    calls_per_branch = pilot["resources"]["calls"] / pilot_branches
    info["grid"] = {
        "cells_per_source": len(cells),
        "nominal_branches": nominal,
        "expected_executable_branches_at_pilot_applicability": expected,
        "expected_branch_calls": round(expected * calls_per_branch),
        "source_calls_max": 600 * 3,
        "max_output_token_budget": (round(expected * calls_per_branch) + 1800) * 768,
        "cells": [c.model_dump() for c in cells],
    }
    checks["budget_matches_spec"] = (
        abs(spec["resource_budget"]["branches_expected"] - expected) <= 1
        and spec["resource_budget"]["branches_nominal"] == nominal
    )
    info["planned_non_applicable"] = spec["planned_non_applicable_combinations"]
    info["hashes"] = {"sources": src.config_hash, "injection": inj.config_hash}
    report = {"ok": all(checks.values()), "checks": checks, **info}
    out = Path("results/tables/p5/main_manifest_validation.json")
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(
        json.dumps(
            {
                "ok": report["ok"],
                "checks": checks,
                "grid": {k: v for k, v in info["grid"].items() if k != "cells"},
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
