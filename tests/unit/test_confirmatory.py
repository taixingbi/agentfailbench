"""P6 confirmatory analysis (experiments/confirmatory.py) and execution approval (D-049)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from multiagentfailbench.experiments.confirmatory import (
    bootstrap_ci,
    fault_pairs,
    holm,
    interaction_pairs,
    placebo_vs_identity_pairs,
    restriction_cost_pairs,
    run_plan,
    sign_flip_p,
    task_means,
)
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    approval_path,
    require_execution_approval,
)

PLAN = Path(__file__).resolve().parents[2] / "configs/analysis/main_study_v1_analysis_plan.json"


def rec(task, rep, kind, loc, ctx="full", sev="S0", ok=True, variant=None, **kw):
    return {
        "task_id": task,
        "domain": "math" if task.startswith("m") else "qa",
        "source": f"{task}_r{rep}",
        "rep": rep,
        "kind": kind,
        "loc": loc,
        "ctx": ctx,
        "sev": sev,
        "variant": variant,
        "final_ok": ok,
        "id_ok": kw.pop("id_ok", True),
        "cand_ok": kw.pop("cand_ok", True),
        "decision": "accept",
        "propagation": kw.pop("propagation", None),
        "solvable": kw.pop("solvable", True),
        **kw,
    }


def test_fault_vs_placebo_uses_placebo_mean_and_never_subtracts_disagreement():
    rs = [
        rec("m1", 0, "identity", "L2", ok=True),
        rec("m1", 0, "P0", "L2", variant="a", ok=True),
        rec("m1", 0, "P0", "L2", variant="b", ok=False),
        rec("m1", 0, "P0", "L2", variant="c", ok=True),
        rec("m1", 0, "F2", "L2", sev="S1", ok=False),
    ]
    pairs, miss = fault_pairs(
        rs, kind="F2", loc="L2", ctx="full", severities=["S1"], reference="placebo"
    )
    assert [round(p.value, 6) for p in pairs] == [round(2 / 3, 6)]  # placebo mean 2/3 − 0
    ident, _ = fault_pairs(
        rs, kind="F2", loc="L2", ctx="full", severities=["S1"], reference="identity"
    )
    assert [p.value for p in ident] == [1.0]
    pi, _ = placebo_vs_identity_pairs(rs, loc="L2", ctx="full")
    assert round(pi[0].value, 6) == round(1 / 3, 6)
    assert miss["fault_branches"] == 1


def test_unscored_fault_branches_are_excluded_and_counted():
    rs = [
        rec("m1", 0, "P0", "L2", variant="a", ok=True),
        rec("m1", 0, "F2", "L2", sev="S1", ok=None),
    ]
    pairs, miss = fault_pairs(
        rs, kind="F2", loc="L2", ctx="full", severities=["S1"], reference="placebo"
    )
    assert pairs == [] and miss["unscored_fault_excluded"] == 1
    pairs, miss = fault_pairs(
        rs,
        kind="F2",
        loc="L2",
        ctx="full",
        severities=["S1"],
        reference="placebo",
        unscored_fault_as=1.0,
    )
    assert [p.value for p in pairs] == [0.0] and miss["unscored_fault_imputed"] == 1


def test_task_means_weight_tasks_equally():
    rs = [rec("m1", r, "P0", "L2", variant="a", ok=True) for r in range(3)]
    rs += [rec("m1", r, "F2", "L2", sev=s, ok=False) for r in range(3) for s in ("S1", "S2")]
    rs += [rec("q1", 0, "P0", "L2", variant="a", ok=True), rec("q1", 0, "F2", "L2", sev="S1")]
    pairs, _ = fault_pairs(
        rs, kind="F2", loc="L2", ctx="full", severities=["S1", "S2"], reference="placebo"
    )
    assert task_means(pairs) == {"m1": 1.0, "q1": 0.0}


def test_interaction_and_restriction_cost_are_separate():
    rs = []
    for ctx in ("full", "restricted"):
        rs.append(rec("m1", 0, "identity", "L1", ctx=ctx, ok=True))
        rs.append(rec("m1", 0, "F1", "L1", ctx=ctx, sev="S1", ok=(ctx == "full")))
    pairs, _ = interaction_pairs(rs, severities=["S1"], reference="identity")
    assert [p.value for p in pairs] == [1.0]  # (1 − 0) − (1 − 1)
    cost, _ = restriction_cost_pairs(rs)
    assert [p.value for p in cost] == [0.0]


def test_sign_flip_and_bootstrap_are_deterministic_and_sane():
    vals = [0.5, 0.25, 0.75, 1.0, 0.5, 0.25, 0.5, 0.75, 0.5, 1.0]
    p1 = sign_flip_p(vals, 5000, 7)
    assert p1 == sign_flip_p(vals, 5000, 7) and p1 < 0.01
    assert sign_flip_p([0.5, -0.5] * 10, 2000, 7) > 0.9
    lo, hi = bootstrap_ci(vals, 2000, 7)
    assert lo <= sum(vals) / len(vals) <= hi
    assert bootstrap_ci(vals, 2000, 7) == (lo, hi)


def test_holm_step_down():
    adj = holm({"H1": 0.01, "H2": 0.04})
    assert adj == {"H1": 0.02, "H2": 0.04}
    assert holm({"H1": 0.04, "H2": 0.03}) == {"H2": 0.06, "H1": 0.06}


def test_run_plan_on_synthetic_records_flags_support_only_for_positive_effects():
    plan = json.loads(PLAN.read_text())
    plan["statistics"].update(n_perm_primary=2000, n_perm_secondary=500, bootstrap_b=500)
    rs = []
    for i in range(30):
        t = f"m{i}" if i % 2 else f"q{i}"
        for loc in ("L1", "L2"):
            rs.append(rec(t, 0, "identity", loc, ok=True))
            for v in "abc":
                rs.append(rec(t, 0, "P0", loc, variant=v, ok=True))
            # H1 (L2) strong degradation; H2 (L1) improvement (wrong direction)
            rs.append(rec(t, 0, "F2", loc, sev="S1", ok=(loc == "L1")))
        rs.append(rec(t, 0, "identity", "L1", ctx="restricted", ok=True))
    rep = run_plan(rs, plan)
    assert rep["primary"]["H1"]["supported"] is True
    assert rep["primary"]["H2"]["supported"] is False
    h1 = rep["primary"]["H1"]
    assert h1["primary_fault_vs_placebo"]["estimate"] == 1.0
    assert h1["clean_vs_placebo"]["estimate"] == 0.0


def test_execution_approval_gate(tmp_path):
    h = "sha256:" + "ab" * 32
    # not required, or mock: never gated
    require_execution_approval(name="x", config_hash=h, required=False, backend="openai_compat")
    require_execution_approval(
        name="x", config_hash=h, required=True, backend="mock", root=tmp_path
    )
    with pytest.raises(ExperimentError, match="does not authorize"):
        require_execution_approval(
            name="x", config_hash=h, required=True, backend="openai_compat", root=tmp_path
        )
    p = approval_path("x", h, tmp_path)
    p.write_text(json.dumps({"config_name": "x", "config_hash": "sha256:" + "cd" * 32}))
    with pytest.raises(ExperimentError, match=r"lacks|is for"):
        require_execution_approval(
            name="x", config_hash=h, required=True, backend="openai_compat", root=tmp_path
        )
    p.write_text(
        json.dumps(
            {
                "config_name": "x",
                "config_hash": h,
                "approved_by": "user",
                "approved_at": "2026-12-02T00:00:00Z",
                "authorization": "P7 authorization text reference",
            }
        )
    )
    require_execution_approval(
        name="x", config_hash=h, required=True, backend="openai_compat", root=tmp_path
    )
