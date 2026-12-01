"""MAST observational summary. Descriptive statistics only, never causal evidence.

Kept in a separate package from controlled-experiment code. Nothing here produces Tasks.
"""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from pathlib import Path

from multiagentfailbench.datasets.sources import load_source, verify_raw

MODE_NAMES = {
    "1.1": "Disobey Task Specification",
    "1.2": "Disobey Role Specification",
    "1.3": "Step Repetition",
    "1.4": "Loss of Conversation History",
    "1.5": "Unaware of Termination Conditions",
    "2.1": "Conversation Reset",
    "2.2": "Fail to Ask for Clarification",
    "2.3": "Task Derailment",
    "2.4": "Information Withholding",
    "2.5": "Ignored Other Agent's Input",
    "2.6": "Action-Reasoning Mismatch",
    "3.1": "Premature Termination",
    "3.2": "Weak Verification",
    "3.3": "No or Incorrect Verification",
}


def _definitions_names(path: Path) -> dict[str, str]:
    names = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(\d\.\d)\s+([^:]+):", line)
        if m:
            names[m.group(1)] = m.group(2).strip()
    return names


def summarize(raw_root: Path = Path("data/raw")) -> dict:
    source = load_source("mast")
    status = verify_raw(source, raw_root)
    if any(v != "ok" for v in status.values()):
        raise FileNotFoundError(f"MAST raw files missing: {status}")
    d = source.raw_dir(raw_root)

    defs = _definitions_names(d / "taxonomy/definitions.txt")
    if defs != MODE_NAMES:
        raise ValueError(f"MAST definitions changed: {defs}")

    full = json.loads((d / "MAD_full_dataset.json").read_text(encoding="utf-8"))
    n = len(full)
    modes = list(MODE_NAMES)
    bad_values = Counter(v for r in full for v in r["mast_annotation"].values() if v not in (0, 1))
    freq = Counter()
    by_mas: dict[str, Counter] = {}
    by_bench: dict[str, Counter] = {}
    n_by_mas, n_by_bench = Counter(), Counter()
    per_trace = Counter()
    pairs = Counter()
    for r in full:
        ann = r["mast_annotation"]
        active = [m for m in modes if ann.get(m) == 1]
        per_trace[len(active)] += 1
        for m in active:
            freq[m] += 1
            by_mas.setdefault(r["mas_name"], Counter())[m] += 1
            by_bench.setdefault(r["benchmark_name"], Counter())[m] += 1
        n_by_mas[r["mas_name"]] += 1
        n_by_bench[r["benchmark_name"]] += 1
        for a, b in itertools.combinations(active, 2):
            pairs[(a, b)] += 1

    category = {"FC1": modes[:5], "FC2": modes[5:11], "FC3": modes[11:]}
    any_in_cat = {
        c: sum(1 for r in full if any(r["mast_annotation"].get(m) == 1 for m in ms))
        for c, ms in category.items()
    }

    human = json.loads((d / "MAD_human_labelled_dataset.json").read_text(encoding="utf-8"))
    human_modes: dict[str, dict[str, dict[str, int]]] = {}
    for tr in human:
        rnd = human_modes.setdefault(tr["round"], {})
        for a in tr["annotations"]:
            name = a["failure mode"].split("\n", 1)[0].strip()
            votes = sum(bool(a[k]) for k in ("annotator_1", "annotator_2", "annotator_3"))
            e = rnd.setdefault(
                name, {"traces": 0, "majority_positive": 0, "unanimous_positive": 0, "split": 0}
            )
            e["traces"] += 1
            e["majority_positive"] += votes >= 2
            e["unanimous_positive"] += votes == 3
            e["split"] += votes in (1, 2)

    return {
        "source": {
            "revision": source.revision.value,
            "taxonomy_revision": source.taxonomy_files.revision.value,
        },
        "caveat": (
            "Observational frequencies over the released traces. They reflect which "
            "systems, benchmarks and models were sampled, and how labels were produced. "
            "They are not causal evidence and not population estimates."
        ),
        "full_dataset": {
            "traces": n,
            "non_binary_label_values": {str(k): v for k, v in bad_values.items()},
            "non_binary_handling": "null labels are counted as not present",
            "traces_by_mas": dict(n_by_mas.most_common()),
            "traces_by_benchmark": dict(n_by_bench.most_common()),
            "traces_by_llm": dict(Counter(r["llm_name"] for r in full).most_common()),
            "mode_frequency": {
                m: {"name": MODE_NAMES[m], "traces": freq[m], "share": round(freq[m] / n, 4)}
                for m in modes
            },
            "category_any": {
                c: {"traces": v, "share": round(v / n, 4)} for c, v in any_in_cat.items()
            },
            "modes_per_trace": dict(sorted(per_trace.items())),
            "top_cooccurring_pairs": [
                {"pair": list(p), "traces": c} for p, c in pairs.most_common(10)
            ],
            "mode_share_by_mas": {
                mas: {m: round(c[m] / n_by_mas[mas], 3) for m in modes}
                for mas, c in sorted(by_mas.items())
            },
        },
        "human_labelled": {
            "traces": len(human),
            "note": (
                "Taxonomy-development rounds; mode names differ between rounds, so counts "
                "are reported per round. 3 annotators per trace; 'split' = 1 or 2 votes."
            ),
            "traces_by_round": dict(Counter(t["round"] for t in human)),
            "modes_by_round": human_modes,
        },
    }
