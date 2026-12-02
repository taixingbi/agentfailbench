"""P10-B01: outcome-independent task split, disjoint from every pilot, main (P7) and P8 task.

Per dataset (GSM8K, HotpotQA): the eligible normalized IDs (P2 eligibility), minus every ID in
the pilot and main-candidate manifests (so the P7 confirmatory set and all pilot tasks are
excluded), sorted, then a seeded sample of 100: the first 50 are `p10_dev` (calibration,
thresholds, training), the next 50 are `p10_eval` (independent evaluation). No model outcome is
read. Writes data/p10/{tasks,references}.jsonl (git-ignored) and data/manifests/p10_split.json.

    uv run python scripts/p10_build_split.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from multiagentfailbench.canonical import derive_seed, file_sha256
from multiagentfailbench.datasets.prepare import NORMALIZED_ROOT, _eligible_ids

SEED = 20261210
VERSION = "p10-split-v1"
N_DEV, N_EVAL = 50, 50


def main() -> None:
    used = set()
    for m in ("pilot_manifest.json", "main_candidate_manifest.json"):
        d = json.loads(Path("data/manifests", m).read_text())
        used |= {t for ds in d["datasets"].values() for t in ds["task_ids"]}
    used |= set(json.loads(Path("data/manifests/p8_split.json").read_text())["subsets"]["p8_all"])
    subsets: dict[str, list[str]] = {"p10_dev": [], "p10_eval": []}
    out = Path("data/p10")
    out.mkdir(parents=True, exist_ok=True)
    tasks, refs = [], []
    for name in ("gsm8k", "hotpotqa"):
        ids = [i for i in _eligible_ids(name, NORMALIZED_ROOT) if i not in used]
        order = random.Random(derive_seed(SEED, name, VERSION)).sample(ids, k=N_DEV + N_EVAL)
        subsets["p10_dev"] += order[:N_DEV]
        subsets["p10_eval"] += order[N_DEV:]
        chosen = set(order)
        rows = [
            json.loads(ln)
            for ln in (NORMALIZED_ROOT / name / "tasks.jsonl").read_text().splitlines()
            if ln.strip()
        ]
        rows = [r for r in rows if r["task_id"] in chosen]
        rids = {r["reference_id"] for r in rows}
        tasks += rows
        refs += [
            json.loads(ln)
            for ln in (NORMALIZED_ROOT / name / "references.jsonl").read_text().splitlines()
            if ln.strip() and json.loads(ln)["reference_id"] in rids
        ]
    tasks.sort(key=lambda r: r["task_id"])
    refs.sort(key=lambda r: r["reference_id"])
    (out / "tasks.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in tasks))
    (out / "references.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in refs)
    )
    assert len(tasks) == len(refs) == 2 * (N_DEV + N_EVAL)
    assert not (set(subsets["p10_dev"]) | set(subsets["p10_eval"])) & used
    manifest = {
        "kind": "task_subsets",
        "manifest_version": "1",
        "status": "P10 split (outcome-independent); never overlaps pilot, main or P8",
        "procedure": {
            "rule": "eligible normalized IDs minus pilot, main-candidate and P8 IDs; sorted; "
            "random.Random(derive_seed(20261210, dataset, 'p10-split-v1')).sample(ids, 100); "
            "first 50 p10_dev, next 50 p10_eval",
            "outcome_independent": True,
            "model_outcomes_inspected": False,
        },
        "files": {
            "tasks": "data/p10/tasks.jsonl",
            "tasks_sha256": file_sha256(out / "tasks.jsonl"),
            "references": "data/p10/references.jsonl",
            "references_sha256": file_sha256(out / "references.jsonl"),
        },
        "subsets": {
            **{k: sorted(v) for k, v in subsets.items()},
            "p10_all": sorted(subsets["p10_dev"] + subsets["p10_eval"]),
        },
    }
    Path("data/manifests/p10_split.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    )
    print({k: len(v) for k, v in manifest["subsets"].items()}, manifest["files"]["tasks_sha256"])


if __name__ == "__main__":
    main()
