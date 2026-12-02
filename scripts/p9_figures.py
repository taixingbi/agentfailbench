"""P9-B04: publication figures and tables generated ONLY from audited result files.

    uv run --with matplotlib python scripts/p9_figures.py \
        --p7 results/tables/p7/p7_confirmatory.json --p8 results/tables/p8/p8_analysis.json \
        --ml results/tables/p8/p8_ml.json --out paper/figures

No number is typed by hand: every plotted or tabulated value is read from the inputs, and
`values.json` records each figure's source keys and values for the verification step (G9).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 200, "figure.dpi": 100})
C = {"fault": "#c0392b", "placebo": "#7f8c8d", "clean": "#2c3e50", "acc": "#2471a3",
     "alt": "#d68910", "good": "#1e8449"}
VALUES: dict = {}


def errbar(ax, ys, ests, cis, color, label=None, offset=0.0):
    for y, e, ci in zip(ys, ests, cis, strict=True):
        if e is None:
            continue
        ax.errorbar(e, y + offset, xerr=[[e - ci[0]], [ci[1] - e]] if ci else None,
                    fmt="o", color=color, capsize=3, ms=4, label=label)
        label = None


def fig_architecture(out):
    fig, ax = plt.subplots(figsize=(7.2, 2.4))
    ax.axis("off")
    boxes = {"Planner": 0.08, "Executor": 0.42, "Verifier": 0.76}
    for name, x in boxes.items():
        ax.add_patch(FancyBboxPatch((x, 0.45), 0.16, 0.25, boxstyle="round,pad=0.02",
                                    fc="#eaf2f8", ec=C["clean"]))
        ax.text(x + 0.08, 0.575, name, ha="center", va="center", fontsize=10)
    for x0, x1, lab in ((0.26, 0.40, "L1: plan\n(facts, subtasks)"),
                        (0.60, 0.74, "L2: candidate\n(answer, reasoning)")):
        ax.add_patch(FancyArrowPatch((x0, 0.575), (x1, 0.575), arrowstyle="-|>",
                                     mutation_scale=12, color=C["clean"]))
        ax.text((x0 + x1) / 2, 0.82, lab, ha="center", fontsize=8)
        ax.text((x0 + x1) / 2, 0.22,
                "identity | placebo P0a/b/c\n| F1 loss | F2 corruption", ha="center",
                fontsize=7, color=C["fault"])
    ax.text(0.5, 0.02, "Frozen clean source trace -> replay verbatim up to the edge -> deliver "
            "identity / placebo / fault message -> re-run downstream agents with the source seed",
            ha="center", fontsize=7.5)
    fig.savefig(out / "fig1_architecture.pdf", bbox_inches="tight")
    fig.savefig(out / "fig1_architecture.png", bbox_inches="tight")
    plt.close(fig)


def fig_f2(p7, out):
    rows = []
    for h, lab in (("H1", "H1: F2 at executor→verifier (L2)"),
                   ("H2", "H2: F2 at planner→executor (L1)")):
        v = p7["primary"][h]
        rows.append((lab, v))
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    ys = list(range(len(rows)))[::-1]
    errbar(ax, ys, [r[1]["primary_fault_vs_placebo"]["estimate"] for r in rows],
           [r[1]["primary_fault_vs_placebo"]["ci95"] for r in rows], C["fault"],
           "placebo − fault (primary)", 0.18)
    errbar(ax, ys, [r[1]["clean_vs_fault"]["estimate"] for r in rows],
           [r[1]["clean_vs_fault"]["ci95"] for r in rows], C["clean"], "identity − fault", 0.0)
    errbar(ax, ys, [r[1]["clean_vs_placebo"]["estimate"] for r in rows],
           [r[1]["clean_vs_placebo"]["ci95"] for r in rows], C["placebo"],
           "identity − placebo", -0.18)
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks(ys, [r[0] for r in rows])
    ax.set_xlabel("Difference in task success (task-level mean, 95% task bootstrap CI)")
    ax.legend(frameon=False, fontsize=7, loc="lower right")
    for h, v in rows:
        VALUES.setdefault("fig2_f2_effects", {})[h] = {
            k: {kk: v[k].get(kk) for kk in ("estimate", "ci95", "tasks")}
            for k in ("primary_fault_vs_placebo", "clean_vs_fault", "clean_vs_placebo")
        }
    fig.savefig(out / "fig2_f2_effects.pdf", bbox_inches="tight")
    fig.savefig(out / "fig2_f2_effects.png", bbox_inches="tight")
    plt.close(fig)


def fig_f1(p7, out):
    s = p7["secondary"]["S1_F1_context_interaction"]
    keys = [("injection_induced_degradation_full", "F1 effect, full context (C00−C01)"),
            ("injection_induced_degradation_restricted", "F1 effect, restricted (C10−C11)"),
            ("interaction_vs_identity", "Interaction (restricted − full)"),
            ("interaction_vs_placebo", "Interaction, placebo reference"),
            ("restriction_induced_degradation_clean", "Restriction cost, clean (C00−C10)")]
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    ys = list(range(len(keys)))[::-1]
    errbar(ax, ys, [s[k]["estimate"] for k, _ in keys], [s[k]["ci95"] for k, _ in keys],
           C["acc"])
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks(ys, [lab for _, lab in keys])
    ax.set_xlabel("Difference in task success (95% task bootstrap CI)")
    VALUES["fig3_f1_context"] = {k: {kk: s[k].get(kk) for kk in ("estimate", "ci95", "tasks")}
                                 for k, _ in keys}
    fig.savefig(out / "fig3_f1_context.pdf", bbox_inches="tight")
    fig.savefig(out / "fig3_f1_context.png", bbox_inches="tight")
    plt.close(fig)


def fig_placebo(p8, out):
    prof = p8["b06"].get("p7_placebo_profile_EXPLORATORY_P7_data", {})
    keys = sorted(prof)
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    ys = list(range(len(keys)))[::-1]
    errbar(ax, ys, [prof[k]["flip_rate"]["est"] for k in keys],
           [prof[k]["flip_rate"]["ci95"] for k in keys], C["placebo"], "correctness flip rate",
           0.12)
    errbar(ax, ys, [prof[k]["signed_change_placebo_minus_identity"]["est"] for k in keys],
           [prof[k]["signed_change_placebo_minus_identity"]["ci95"] for k in keys], C["acc"],
           "signed change (placebo − identity)", -0.12)
    idr = p8["b06"].get("p7_identity_replay_vs_source_EXPLORATORY_P7_data", {})
    a1 = (idr.get("L1/full", {}).get("success_agreement") or {}).get("est")
    a2 = (idr.get("L2/full", {}).get("success_agreement") or {}).get("est")
    if a1 is not None and a2 is not None:
        ax.set_title(
            f"Seed-matched identity replay success agreement: L1 {a1:.3f}, L2 {a2:.3f}",
            fontsize=8,
        )
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks(ys, keys)
    ax.set_xlabel("Rate / difference vs matched identity branch (P7 data, exploratory)")
    ax.legend(frameon=False, fontsize=7)
    VALUES["fig4_placebo"] = {k: {"flip": prof[k]["flip_rate"],
                                  "signed": prof[k]["signed_change_placebo_minus_identity"]}
                              for k in keys} | {"identity_agreement": idr}
    fig.savefig(out / "fig4_placebo.pdf", bbox_inches="tight")
    fig.savefig(out / "fig4_placebo.png", bbox_inches="tight")
    plt.close(fig)


def fig_transitions(p8, out):
    prof = p8["b01"].get("p7_branches_EXPLORATORY_P7_data", {})
    keys = [k for k in ("identity/L2/full", "P0/L2/full", "F1/L2/full", "F2/L2/full",
                        "identity/L1/full", "F2/L1/full") if k in prof]
    keys += ["P8 natural (B3)"]
    data = {k: prof[k] for k in keys if k in prof}
    data["P8 natural (B3)"] = p8["b01"]["p8_states"]["all"]
    fig, axes = plt.subplots(1, len(keys), figsize=(1.35 * len(keys), 1.9))
    for ax, k in zip(axes, keys, strict=True):
        t = data[k]["transitions"]
        m = [[t.get("C->C", 0), t.get("C->I", 0)], [t.get("I->C", 0), t.get("I->I", 0)]]
        ax.imshow(m, cmap="Blues")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, m[i][j], ha="center", va="center", fontsize=7)
        ax.set_xticks([0, 1], ["C", "I"])
        ax.set_yticks([0, 1], ["C", "I"])
        ax.set_title(k, fontsize=6.5)
        ax.set_xlabel("final", fontsize=7)
        if ax is axes[0]:
            ax.set_ylabel("candidate", fontsize=7)
        VALUES.setdefault("fig5_transitions", {})[k] = t
    fig.savefig(out / "fig5_transitions.pdf", bbox_inches="tight")
    fig.savefig(out / "fig5_transitions.png", bbox_inches="tight")
    plt.close(fig)
    # verifier-induced degradation rate (C->I | C) by branch type
    fig, ax = plt.subplots(figsize=(5.6, 2.4))
    ys = list(range(len(keys)))[::-1]
    errbar(ax, ys, [data[k]["C_to_I_rate_given_C"]["est"] for k in keys],
           [data[k]["C_to_I_rate_given_C"]["ci95"] for k in keys], C["fault"])
    ax.set_yticks(ys, keys)
    ax.set_xlabel("Verifier-induced degradation P(final wrong | candidate correct)")
    VALUES["fig6_vid"] = {k: data[k]["C_to_I_rate_given_C"] for k in keys}
    fig.savefig(out / "fig6_verifier_degradation.pdf", bbox_inches="tight")
    fig.savefig(out / "fig6_verifier_degradation.png", bbox_inches="tight")
    plt.close(fig)


def fig_topology(p8, out):
    ev = p8["b03"]["eval"]
    arms = [a for a in ev if a != "paired_differences"]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    for a in arms:
        x, y = ev[a]["calls"], ev[a]["accuracy"]
        ax.errorbar(x, y["est"], yerr=[[y["est"] - y["ci95"][0]], [y["ci95"][1] - y["est"]]],
                    fmt="o", capsize=3, ms=4)
        ax.annotate(a, (x, y["est"]), fontsize=6.5, xytext=(4, 2), textcoords="offset points")
    ax.set_xlabel("Model calls per task")
    ax.set_ylabel("Accuracy (P8 eval, 95% CI)")
    VALUES["fig7_topology"] = {a: {"calls": ev[a]["calls"], "acc": ev[a]["accuracy"],
                                   "tokens": ev[a]["mean_tokens"]} for a in arms}
    fig.savefig(out / "fig7_topology.pdf", bbox_inches="tight")
    fig.savefig(out / "fig7_topology.png", bbox_inches="tight")
    plt.close(fig)


def fig_cost(p8, out):
    seen, pts = set(), []
    for p in p8["b04"]["eval_points"]:  # identical (policy, calls, success) across budgets: once
        k = (p["policy"], p["extra_calls"], p["success"])
        if k not in seen:
            seen.add(k)
            pts.append(p)
    fr = p8["b04"]["eval_pareto_frontier"]
    best_at = {}
    for p in fr:  # one label per frontier coordinate
        best_at.setdefault((p["extra_calls"], p["success"]), p)
    front = {(p["budget"], p["policy"]) for p in best_at.values()}
    fig, ax = plt.subplots(figsize=(5.6, 3.2))
    for p in pts:
        on = (p["budget"], p["policy"]) in front
        ax.scatter(p["extra_calls"], p["success"], s=18 if on else 9,
                   color=C["good"] if on else C["placebo"], zorder=3 if on else 2)
        if on:
            ax.annotate(f"{p['policy']} ({p['budget']})", (p["extra_calls"], p["success"]),
                        fontsize=6, xytext=(3, 2), textcoords="offset points")
    v2 = p8["b02"]["eval"]
    for arm in ("V0_none", "V1_rewriting", "V4_selective_revision"):
        ax.scatter(v2[arm]["mean_calls"] - 3, v2[arm]["accuracy"]["est"], marker="s",
                   color=C["alt"], s=14)
        ax.annotate(arm, (v2[arm]["mean_calls"] - 3, v2[arm]["accuracy"]["est"]), fontsize=6,
                    xytext=(3, -8), textcoords="offset points", color=C["alt"])
    ax.set_xlabel("Additional model calls relative to the 3-call B3 chain")
    ax.set_ylabel("Success (P8 eval)")
    VALUES["fig8_cost"] = {"points": pts, "frontier": sorted(front),
                           "verifier_arms": {a: v2[a] for a in ("V0_none", "V1_rewriting",
                                                                "V4_selective_revision")}}
    fig.savefig(out / "fig8_accuracy_cost.pdf", bbox_inches="tight")
    fig.savefig(out / "fig8_accuracy_cost.png", bbox_inches="tight")
    plt.close(fig)
    # selective recovery by budget
    b = p8["b04"]["budgets"]
    pols = ["no_recovery", "best_fixed_on_dev", "confidence_logprob", "risk_aware_logreg",
            "oracle_upper_bound"]
    fig, ax = plt.subplots(figsize=(5.6, 2.8))
    for i, pol in enumerate(pols):
        xs, ys, lo, hi = [], [], [], []
        for k in ("B0", "B1", "B2", "B3"):
            m = b[k]["eval"].get(pol)
            if m and "success" in m:
                xs.append(int(k[1]) + (i - 2) * 0.06)
                ys.append(m["success"]["est"])
                lo.append(m["success"]["est"] - m["success"]["ci95"][0])
                hi.append(m["success"]["ci95"][1] - m["success"]["est"])
        ax.errorbar(xs, ys, yerr=[lo, hi], fmt="o", ms=3, capsize=2, label=pol,
                    ls="--" if pol == "oracle_upper_bound" else "-")
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xlabel("Additional call budget B")
    ax.set_ylabel("Success (P8 eval)")
    ax.legend(frameon=False, fontsize=6.5)
    VALUES["fig9_recovery"] = {k: {p: b[k]["eval"].get(p, {}).get("success") for p in pols}
                               for k in b}
    fig.savefig(out / "fig9_selective_recovery.pdf", bbox_inches="tight")
    fig.savefig(out / "fig9_selective_recovery.png", bbox_inches="tight")
    plt.close(fig)


def fig_calibration(p8, ml, out):
    fig, ax = plt.subplots(figsize=(3.6, 3.2))
    ax.plot([0, 1], [0, 1], color="k", lw=0.6)
    cal = p8["b02"]["eval"]["calibration"]
    for k, col in (("logprob_p_cand_vs_c0", C["acc"]), ("prompted_conf_vs_c0", C["alt"])):
        c = cal.get(k)
        if c:
            ax.plot([b["mean_p"] for b in c["curve"]], [b["frac"] for b in c["curve"]], "-o",
                    ms=3, color=col, label=f"{k} (ECE {c['ece']})")
    lr = ml["targets"]["f_wrong"]["logreg"]["eval_calibration"]
    if lr:
        ax.plot([b["mean_p"] for b in lr], [b["frac_pos"] for b in lr], "-s", ms=3,
                color=C["fault"], label="logreg P(final wrong)")
    ax.set_xlabel("Predicted probability")
    ax.set_ylabel("Observed frequency")
    ax.legend(frameon=False, fontsize=6)
    VALUES["fig10_calibration"] = {"b02": cal, "logreg_f_wrong": lr}
    fig.savefig(out / "fig10_calibration.pdf", bbox_inches="tight")
    fig.savefig(out / "fig10_calibration.png", bbox_inches="tight")
    plt.close(fig)


def fmt(m):
    if m is None:
        return "—"
    e = m.get("estimate", m.get("est"))
    ci = m.get("ci95")
    if e is None:
        return "—"
    return f"{e:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else f"{e:.3f}"


def tables(p7, p8, ml, out):
    L = ["# Tables (generated by scripts/p9_figures.py from audited result files)\n"]
    L.append("## T1. Confirmatory primary results (P7)\n")
    L.append("| Hypothesis | placebo − fault | identity − fault | identity − placebo | tasks | "
             "sign-flip p | Holm p | supported |")
    L.append("|---|---|---|---|---:|---:|---:|---|")
    for h in ("H1", "H2"):
        v = p7["primary"][h]
        pf = v["primary_fault_vs_placebo"]
        L.append(f"| {h} | {fmt(pf)} | {fmt(v['clean_vs_fault'])} | {fmt(v['clean_vs_placebo'])}"
                 f" | {pf['tasks']} | {pf['p_two_sided']} | {v['holm_adjusted_p']} |"
                 f" {v['supported']} |")
    L.append("\n## T2. Key secondary S1 (F1 × context)\n")
    L.append("| Quantity | estimate [95% CI] | tasks | p |")
    L.append("|---|---|---:|---:|")
    for k, v in p7["secondary"]["S1_F1_context_interaction"].items():
        L.append(f"| {k} | {fmt(v)} | {v.get('tasks')} | {v.get('p_two_sided')} |")
    L.append("\n## T3. Verifier architectures (P8 eval)\n")
    L.append("| Arm | accuracy | recovery I→C | harmful C→I | calls | tokens |")
    L.append("|---|---|---|---|---:|---:|")
    for a, v in p8["b02"]["eval"].items():
        if a.startswith("V"):
            L.append(f"| {a} | {fmt(v['accuracy'])} | {fmt(v['recovery_I_to_C_given_C0_wrong'])}"
                     f" | {fmt(v['harmful_C_to_I_given_C0_correct'])} | {v['mean_calls']} |"
                     f" {v['mean_tokens']} |")
    L.append("\n## T4. Topology (P8 eval)\n")
    L.append("| Arm | accuracy | calls | tokens | latency ms |")
    L.append("|---|---|---:|---:|---:|")
    for a, v in p8["b03"]["eval"].items():
        if a != "paired_differences":
            L.append(f"| {a} | {fmt(v['accuracy'])} | {v['calls']} | {v['mean_tokens']} |"
                     f" {v['mean_latency_ms']} |")
    L.append("\n## T5. Selective recovery (P8 eval)\n")
    L.append("| Budget | Policy | success | net gain vs keep | degradation P(wrong|F correct) | "
             "extra calls |")
    L.append("|---|---|---|---|---|---:|")
    for k, v in p8["b04"]["budgets"].items():
        for pol, m in v["eval"].items():
            if "success" in m:
                L.append(f"| {k} | {pol} | {fmt(m['success'])} | {fmt(m['net_gain_vs_keep'])} |"
                         f" {fmt(m['degradation_given_F_correct'])} | {m['extra_calls']} |")
    L.append("\n## T6. Risk prediction (P8 eval, AUROC / AUPRC / Brier)\n")
    L.append("| Target | logreg | random forest | hist. gradient boosting |")
    L.append("|---|---|---|---|")
    for t, v in ml["targets"].items():
        cells = []
        for mname in ("logreg", "random_forest", "hist_gboost"):
            e = v[mname]["eval"]
            cells.append(f"{e['auroc']} / {e['auprc']} / {e['brier']}")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    (out / "tables.md").write_text("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p7", required=True)
    ap.add_argument("--p8", required=True)
    ap.add_argument("--ml", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    p7 = json.loads(Path(a.p7).read_text())
    p8 = json.loads(Path(a.p8).read_text())
    ml = json.loads(Path(a.ml).read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fig_architecture(out)
    fig_f2(p7, out)
    fig_f1(p7, out)
    fig_placebo(p8, out)
    fig_transitions(p8, out)
    fig_topology(p8, out)
    fig_cost(p8, out)
    fig_calibration(p8, ml, out)
    tables(p7, p8, ml, out)
    (out / "values.json").write_text(json.dumps(VALUES, indent=1, sort_keys=True, default=str))
    print("figures + tables ->", out)


if __name__ == "__main__":
    main()
