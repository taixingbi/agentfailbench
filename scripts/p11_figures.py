"""P11 figures (14) and tables, generated ONLY from results/tables/p11/p11_analysis.json.

uv run --with matplotlib python scripts/p11_figures.py --out paper/figures/p11
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

plt.rcParams.update(
    {"font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 200}
)
VAL: dict = {}


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def eb(ax, x, m, color="#2471a3", horizontal=True, label=None):
    if not m or m.get("est") is None:
        return
    e, ci = m["est"], m.get("ci95") or [m["est"], m["est"]]
    if horizontal:
        ax.errorbar(
            e,
            x,
            xerr=[[e - ci[0]], [ci[1] - e]],
            fmt="o",
            color=color,
            capsize=3,
            ms=4,
            label=label,
        )
    else:
        ax.errorbar(
            x,
            e,
            yerr=[[e - ci[0]], [ci[1] - e]],
            fmt="o",
            color=color,
            capsize=3,
            ms=4,
            label=label,
        )


def box(ax, x, y, w, h, t, fc="#eaf2f8"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01", fc=fc, ec="#2c3e50"))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=7.5)


def arrow(ax, a, b, lab=None):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, color="#2c3e50"))
    if lab:
        ax.text(
            (a[0] + b[0]) / 2,
            (a[1] + b[1]) / 2 + 0.03,
            lab,
            fontsize=7,
            color="#c0392b",
            ha="center",
        )


def fig1(out):
    fig, ax = plt.subplots(figsize=(7.6, 2.6))
    ax.axis("off")
    box(ax, 0.00, 0.55, 0.12, 0.2, "Planner")
    box(ax, 0.17, 0.55, 0.12, 0.2, "Executor\n(cand. A)")
    box(ax, 0.17, 0.10, 0.12, 0.2, "Resampler\n(cand. B)", "#fef9e7")
    box(ax, 0.36, 0.32, 0.13, 0.2, "Disagreement\ndetector")
    box(ax, 0.55, 0.32, 0.14, 0.2, "Strong pairwise\nverifier (select)")
    box(ax, 0.75, 0.32, 0.12, 0.2, "Recovery\ncontroller")
    box(ax, 0.91, 0.32, 0.09, 0.2, "Final\nanswer")
    arrow(ax, (0.12, 0.65), (0.17, 0.65), "L1")
    arrow(ax, (0.29, 0.63), (0.36, 0.47), "L2")
    arrow(ax, (0.29, 0.2), (0.36, 0.37))
    arrow(ax, (0.49, 0.42), (0.55, 0.42), "L3")
    arrow(ax, (0.69, 0.42), (0.75, 0.42), "L4")
    arrow(ax, (0.87, 0.42), (0.91, 0.42), "L5")
    ax.text(
        0.5,
        0.0,
        "L1–L3: semantic message faults (L3 = strong-verifier copy only); L4: control-plane simulation; "
        "L5: not applicable",
        ha="center",
        fontsize=7,
    )
    save(fig, out, "p11_fig01_architecture_fault_locations")


def fig2(A, out):
    p = A["qwen"]["policies_eval"]["B8_AMTV_sep_budgetfull"]
    esc, un = p.get("escalation_rate"), p.get("unresolved_rate")
    VAL["fig02"] = {"escalation_rate": esc, "unresolved_rate": un}
    fig, ax = plt.subplots(figsize=(6.4, 2.2))
    ax.axis("off")
    box(ax, 0, 0.4, 0.18, 0.25, "A + independent B")
    box(ax, 0.26, 0.65, 0.2, 0.22, f"agree → return A\n({1 - esc:.0%})")
    box(ax, 0.26, 0.1, 0.2, 0.22, f"disagree → strong SV\n({esc:.0%})")
    box(ax, 0.55, 0.1, 0.2, 0.22, f"unresolved → 3rd sample\n({un:.0%})")
    box(ax, 0.82, 0.4, 0.18, 0.25, "select existing\ncandidate")
    arrow(ax, (0.18, 0.55), (0.26, 0.75))
    arrow(ax, (0.18, 0.5), (0.26, 0.2))
    arrow(ax, (0.46, 0.2), (0.55, 0.2))
    arrow(ax, (0.46, 0.25), (0.82, 0.5))
    arrow(ax, (0.75, 0.2), (0.82, 0.45))
    arrow(ax, (0.46, 0.76), (0.82, 0.55))
    save(fig, out, "p11_fig02_escalation_flow")


def fig3_4_8_9(A, out):
    cells = A["injection"]["qwen"]["cells"]
    keys = list(cells)
    VAL["fig03_04_08_09"] = cells
    # Fig 3: propagation in the original chain (candidate A' and B4 final) per condition
    fig, ax = plt.subplots(figsize=(6.6, 0.32 * len(keys) + 1))
    for i, k in enumerate(keys):
        eb(
            ax,
            i + 0.12,
            cells[k]["A_prime_correct"],
            "#7f8c8d",
            label="candidate A' correct" if i == 0 else None,
        )
        eb(
            ax,
            i - 0.12,
            cells[k]["B4_success"],
            "#c0392b",
            label="B4 original chain final" if i == 0 else None,
        )
    ax.set_yticks(range(len(keys)), keys)
    ax.set_xlabel(
        "Success (p11_eval, Qwen; 95% task CI). L2/F2/S2 mutates the answer field: A' wrong by design"
    )
    ax.legend(frameon=False, fontsize=7)
    save(fig, out, "p11_fig03_error_propagation_chain")
    # Fig 4: clean (identity) vs faulted, B4 vs AMTV
    fig, ax = plt.subplots(figsize=(6.6, 0.32 * len(keys) + 1))
    for i, k in enumerate(keys):
        eb(
            ax,
            i + 0.12,
            cells[k]["B4_success"],
            "#c0392b",
            label="B4 original chain" if i == 0 else None,
        )
        eb(
            ax,
            i - 0.12,
            cells[k]["AMTV_success"],
            "#1e8449",
            label="AMTV-sep (frozen)" if i == 0 else None,
        )
    ax.set_yticks(range(len(keys)), keys)
    ax.set_xlabel("Final success, clean (identity) vs faulted (p11_eval, Qwen; 95% task CI)")
    ax.legend(frameon=False, fontsize=7)
    save(fig, out, "p11_fig04_clean_vs_faulted_B4_vs_AMTV")
    fig, ax = plt.subplots(figsize=(6.0, 0.3 * len(keys) + 1))
    for i, k in enumerate(keys):
        eb(ax, i, cells[k]["escalation_rate"], "#8e44ad")
    ax.set_yticks(range(len(keys)), keys)
    ax.set_xlabel("AMTV escalation rate by fault condition")
    save(fig, out, "p11_fig08_escalation_by_fault")
    fig, ax = plt.subplots(figsize=(6.6, 0.32 * len(keys) + 1))
    for i, k in enumerate(keys):
        eb(
            ax,
            i + 0.2,
            cells[k]["AMTV_recovery_given_A_wrong"],
            "#1e8449",
            label="AMTV recovery | A' wrong" if i == 0 else None,
        )
        eb(
            ax,
            i + 0.07,
            cells[k]["B4_recovery_given_A_wrong"],
            "#c0392b",
            label="B4 recovery | A' wrong" if i == 0 else None,
        )
        eb(
            ax,
            i - 0.07,
            cells[k]["AMTV_harm_given_A_correct"],
            "#82e0aa",
            label="AMTV harm | A' correct" if i == 0 else None,
        )
        eb(
            ax,
            i - 0.2,
            cells[k]["B4_harm_given_A_correct"],
            "#f1948a",
            label="B4 harm | A' correct" if i == 0 else None,
        )
    ax.set_yticks(range(len(keys)), keys)
    ax.legend(frameon=False, fontsize=6.5)
    ax.set_xlabel("Rate (95% task CI)")
    save(fig, out, "p11_fig09_recovery_and_harm")


def fig5(A, out):
    inj = A["injection"]["qwen"]
    rows = [
        (f"{loc} {arch}", inj[f"placebo_controlled_F2_{loc}"][arch])
        for loc in ("L1", "L2")
        for arch in ("B4", "AMTV")
    ]
    rows.append(("DID B4 − AMTV (pooled)", inj["DID_B4_minus_AMTV_pooled"]))
    VAL["fig05"] = rows
    fig, ax = plt.subplots(figsize=(5.8, 2.4))
    for i, (lab, m) in enumerate(rows[::-1]):
        eb(ax, i, m, "#c0392b" if "B4" in lab and "DID" not in lab else "#1e8449")
    ax.set_yticks(range(len(rows)), [r[0] for r in rows[::-1]])
    ax.axvline(0, color="k", lw=0.6)
    ax.set_xlabel("Placebo − F2 success (task-level, 95% CI)")
    save(fig, out, "p11_fig05_placebo_controlled_effects")


KEY_POL = [
    "B0_single",
    "B1_strong_single",
    "B2_fixed_SC_k3",
    "B2_fixed_SC_k5",
    "B3_ASC_frozen",
    "NoVerifier_A_only",
    "B4_original_chain",
    "B5_strengthened_verifier",
    "B6_resample_no_SV",
    "B7_always_SV",
    "B8_AMTV_sep_budgetfull",
    "AMTV_comb_budgetfull",
    "B9_oracle(A,S1,S2)",
]


def fig6_10_11(A, out):
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for j, (m, col) in enumerate((("qwen", "#2471a3"), ("mistral", "#d35400"))):
        if m not in A:
            continue
        p = A[m]["policies_eval"]
        ks = [k for k in KEY_POL if k in p]
        for i, k in enumerate(ks):
            eb(ax, i + (0.15 if j else -0.15), p[k]["accuracy"], col, label=m if i == 0 else None)
        ax.set_yticks(range(len(ks)), ks, fontsize=7)
    ax.set_xlabel("Accuracy on p11_eval (95% task CI)")
    ax.legend(frameon=False)
    save(fig, out, "p11_fig06_qwen_vs_mistral")
    p = A["qwen"]["policies_eval"]
    VAL["fig10_11"] = {k: p[k] for k in p}
    show = {
        "B0_single": (4, -8),
        "B1_strong_single": (4, -2),
        "B2_fixed_SC_k3": (-62, 6),
        "B2_fixed_SC_k5": (-40, 8),
        "B3_ASC_frozen": (-30, 9),
        "NoVerifier_A_only": (4, -9),
        "B4_original_chain": (4, -3),
        "B5_strengthened_verifier": (4, -3),
        "B6_resample_no_SV": (4, -14),
        "B7_always_SV": (-30, -11),
        "B8_AMTV_sep_budgetfull": (4, -10),
        "AMTV_comb_budgetfull": (4, -10),
        "B9_oracle(A,S1,S2)": (4, 0),
    }
    for xk, xl, fname in (
        ("mean_calls", "Mean model calls per task", "p11_fig10_matched_calls"),
        ("mean_tokens", "Mean tokens per task (in + out)", "p11_fig11_matched_tokens"),
    ):
        fig, ax = plt.subplots(figsize=(5.6, 3.6))
        for k, v in p.items():
            if k not in show:
                continue
            col = "#1e8449" if "AMTV" in k else ("#7f8c8d" if "oracle" in k else "#2471a3")
            a_ = v["accuracy"]
            ax.errorbar(
                v[xk],
                a_["est"],
                yerr=[[a_["est"] - a_["ci95"][0]], [a_["ci95"][1] - a_["est"]]],
                fmt="o",
                ms=3.5,
                color=col,
                capsize=2,
                lw=0.8,
            )
            ax.annotate(
                k.replace("_budgetfull", "").replace("_original_chain", " chain"),
                (v[xk], a_["est"]),
                fontsize=6,
                xytext=show[k],
                textcoords="offset points",
            )
        ax.set_xlabel(xl)
        ax.set_ylabel("Accuracy (Qwen, p11_eval; 95% task CI)")
        save(fig, out, fname)


def fig7(A, out):
    pr = A["primary"].get("H11_2_damage_B4_minus_AMTV")
    p = A["qwen"]["policies_eval"]
    VAL["fig07"] = pr
    fig, ax = plt.subplots(figsize=(5.2, 1.6))
    eb(ax, 0, pr, "#c0392b")
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks([0], ["damage(B4) − damage(AMTV)\n| A correct"])
    ax.set_xlabel("Difference in P(final wrong | executor candidate correct)")
    save(fig, out, "p11_fig07_verifier_induced_degradation")
    del p


def fig12_13(A, out):
    fig, ax = plt.subplots(figsize=(5.6, 2.4))
    rows = []
    for m in ("qwen", "mistral"):
        if m not in A:
            continue
        for sp in ("dev", "eval"):
            c = A[m]["strong_qualification"][sp].get("sep/SV2", {}).get("calibration")
            if c:
                rows.append((f"{m} {sp}", c))
    VAL["fig12"] = rows
    for i, (lab, c) in enumerate(rows):
        ax.barh(
            i + 0.2, c["brier"], height=0.35, color="#2471a3", label="Brier" if i == 0 else None
        )
        ax.barh(i - 0.2, c["ece"], height=0.35, color="#d68910", label="ECE" if i == 0 else None)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.legend(frameon=False)
    ax.set_xlabel("SV2 score calibration (lower is better)")
    save(fig, out, "p11_fig12_verifier_calibration")
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    L = A["qwen"]["light"]["eval"]
    ks = [k for k in L if "resample" in k]
    VAL["fig13"] = {k: L[k] for k in ks}
    for i, k in enumerate(ks):
        eb(
            ax,
            i + 0.15,
            L[k]["P_x_correct_given_agree"],
            "#1e8449",
            label="P(correct | agree)" if i == 0 else None,
        )
        eb(
            ax,
            i - 0.15,
            L[k]["P_x_correct_given_disagree"],
            "#c0392b",
            label="P(correct | disagree)" if i == 0 else None,
        )
    ax.set_yticks(range(len(ks)), ks, fontsize=7)
    ax.legend(frameon=False, fontsize=7)
    ax.set_xlabel("Candidate correctness conditional on agreement (Qwen, p11_eval)")
    save(fig, out, "p11_fig13_agreement_conditioned_correctness")


def fig14(A, out):
    p = A["qwen"]["policies_eval"]
    seq = [("B8_AMTV_sep_budget" + b, "AMTV-sep") for b in ("0", "1", "2", "3", "4", "full")]
    seq2 = [("AMTV_comb_budget" + b, "AMTV-comb") for b in ("0", "1", "2", "3", "4", "full")]
    asc = [(f"B3_ASC_kmax{k}", "ASC") for k in (3, 4, 5)]
    fsc = [("B0_single", "SC"), ("B2_fixed_SC_k3", "SC"), ("B2_fixed_SC_k5", "SC")]
    fig, ax = plt.subplots(figsize=(5.6, 3.2))
    for group, col in ((seq, "#1e8449"), (seq2, "#82e0aa"), (asc, "#2471a3"), (fsc, "#7f8c8d")):
        xs = [p[k]["mean_calls"] for k, _ in group if k in p]
        ys = [p[k]["accuracy"]["est"] for k, _ in group if k in p]
        ax.plot(xs, ys, "-o", ms=3, color=col, label=group[0][1])
        if group is seq:
            for (k, _), x_, y_ in zip([g for g in group if g[0] in p], xs, ys, strict=True):
                ax.annotate(
                    "b" + k.rsplit("budget", 1)[1],
                    (x_, y_),
                    fontsize=6,
                    xytext=(3, -8),
                    textcoords="offset points",
                )
    VAL["fig14"] = {k: p.get(k) for k, _ in seq + seq2 + asc + fsc}
    ax.set_xlabel("Mean model calls per task (AMTV labels: extra-call budget b)")
    ax.set_ylabel("Accuracy (Qwen, p11_eval; point estimates)")
    ax.legend(frameon=False, fontsize=7)
    save(fig, out, "p11_fig14_budget_sensitivity")


def f(m):
    if not m or m.get("est") is None:
        return "—"
    ci = m.get("ci95")
    return f"{m['est']:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else f"{m['est']:.3f}"


def tables(A, out):
    L = [
        "# P11 tables (generated by scripts/p11_figures.py from results/tables/p11/p11_analysis.json)\n",
        "## T11. Primary hypotheses (Qwen, p11_eval)\n",
        "| Hypothesis | estimate [95% CI] | n | p | Holm p | supported |",
        "|---|---|---:|---:|---:|---|",
    ]
    for k, v in A["primary"].items():
        L.append(
            f"| {k} | {f(v)} | {v.get('n')} | {v.get('p_two_sided')} | {v.get('holm_p')} | {v.get('supported')} |"
        )
    for m in ("qwen", "mistral"):
        if m not in A:
            continue
        L += [
            f"\n## T12-{m}. Baselines and AMTV (p11_eval)\n",
            "| Policy | accuracy | mean calls | max calls | mean tokens | escalation |",
            "|---|---|---:|---:|---:|---:|",
        ]
        for k, v in sorted(A[m]["policies_eval"].items()):
            L.append(
                f"| {k} | {f(v['accuracy'])} | {v['mean_calls']} | {v['max_calls']} | {v['mean_tokens']} | {v.get('escalation_rate', '—')} |"
            )
    het = A.get("heterogeneous_mistral_cand_qwen_sv")
    if het:
        L += [
            "\n## T13. Heterogeneous: Mistral candidates, Qwen strong verifier (p11_eval)\n",
            "| Policy | accuracy | mean calls |",
            "|---|---|---:|",
        ]
        for k, v in sorted(het["policies_eval"].items()):
            L.append(f"| {k} | {f(v['accuracy'])} | {v['mean_calls']} |")
    (out / "tables_p11.md").write_text("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--analysis", default="results/tables/p11/p11_analysis.json")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    A = json.loads(Path(a.analysis).read_text())
    fig1(out)
    fig2(A, out)
    fig3_4_8_9(A, out)
    fig5(A, out)
    fig6_10_11(A, out)
    fig7(A, out)
    fig12_13(A, out)
    fig14(A, out)
    tables(A, out)
    (out / "values_p11.json").write_text(json.dumps(VAL, indent=1, sort_keys=True, default=str))
    print("p11 figures ->", out)


if __name__ == "__main__":
    main()
