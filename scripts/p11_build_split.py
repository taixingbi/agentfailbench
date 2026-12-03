"""P11-B01: outcome-independent task split, disjoint from every pilot, main (P7), P8 and P10 task.

Per dataset (GSM8K, HotpotQA): the eligible normalized IDs (P2 eligibility), minus every ID in
the pilot and main-candidate manifests (so the P7 confirmatory set and all pilot tasks are
excluded), sorted, then a seeded sample of 250: the first 100 are `p11_dev` (calibration,
thresholds, training), the next 150 are `p11_eval` (independent evaluation). No model outcome is
read. Writes data/p11/{tasks,references}.jsonl (git-ignored) and data/manifests/p11_split.json.

    uv run python scripts/p11_build_split.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from multiagentfailbench.canonical import derive_seed, file_sha256
from multiagentfailbench.datasets.prepare import NORMALIZED_ROOT, _eligible_ids

SEED = 20261220
VERSION = "p11-split-v1"
N_DEV, N_EVAL = 100, 150


def main() -> None:
    used = set()
    for m in ("pilot_manifest.json", "main_candidate_manifest.json"):
        d = json.loads(Path("data/manifests", m).read_text())
        used |= {t for ds in d["datasets"].values() for t in ds["task_ids"]}
    used |= set(json.loads(Path("data/manifests/p8_split.json").read_text())["subsets"]["p8_all"])
    used |= set(json.loads(Path("data/manifests/p10_split.json").read_text())["subsets"]["p10_all"])
    subsets: dict[str, list[str]] = {"p11_dev": [], "p11_eval": []}
    out = Path("data/p11")
    out.mkdir(parents=True, exist_ok=True)
    tasks, refs = [], []
    for name in ("gsm8k", "hotpotqa"):
        ids = [i for i in _eligible_ids(name, NORMALIZED_ROOT) if i not in used]
        order = random.Random(derive_seed(SEED, name, VERSION)).sample(ids, k=N_DEV + N_EVAL)
        subsets["p11_dev"] += order[:N_DEV]
        subsets["p11_eval"] += order[N_DEV:]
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
    assert not (set(subsets["p11_dev"]) | set(subsets["p11_eval"])) & used
    manifest = {
        "kind": "task_subsets",
        "manifest_version": "1",
        "status": "P11 split (outcome-independent); never overlaps pilot, main, P8 or P10",
        "procedure": {
            "rule": "eligible normalized IDs minus pilot, main-candidate, P8 and P10 IDs; sorted; "
            "random.Random(derive_seed(20261220, dataset, 'p11-split-v1')).sample(ids, 100); "
            "first 100 p11_dev, next 150 p11_eval",
            "outcome_independent": True,
            "model_outcomes_inspected": False,
        },
        "files": {
            "tasks": "data/p11/tasks.jsonl",
            "tasks_sha256": file_sha256(out / "tasks.jsonl"),
            "references": "data/p11/references.jsonl",
            "references_sha256": file_sha256(out / "references.jsonl"),
        },
        "subsets": {
            **{k: sorted(v) for k, v in subsets.items()},
            "p11_all": sorted(subsets["p11_dev"] + subsets["p11_eval"]),
        },
    }
    Path("data/manifests/p11_split.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    )
    print({k: len(v) for k, v in manifest["subsets"].items()}, manifest["files"]["tasks_sha256"])


if __name__ == "__main__":
    main()
