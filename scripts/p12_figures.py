"""P12 figures and tables, generated ONLY from results/tables/p12/p12_analysis.json.

uv run --with matplotlib python scripts/p12_figures.py --out paper/figures/p12
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams.update(
    {"font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 200}
)
SRC = Path("results/tables/p12/p12_analysis.json")
ORDER = [
    "local_mistral7b",
    "local_qwen7b",
    "gemma3_27b",
    "qwen3_32b",
    "gpt_oss_120b",
    "mistral_large_3",
    "deepseek_v32",
]
LABEL = {
    "local_mistral7b": "Mistral-7B (local)",
    "local_qwen7b": "Qwen2.5-7B (local)",
    "gemma3_27b": "Gemma 3 27B",
    "qwen3_32b": "Qwen3-32B",
    "gpt_oss_120b": "gpt-oss-120b",
    "mistral_large_3": "Mistral Large 3",
    "deepseek_v32": "DeepSeek V3.2",
}
COL = {"local": "#7f8c8d", "medium": "#2e86c1", "strong": "#c0392b"}
TIER = {
    "local_mistral7b": "local",
    "local_qwen7b": "local",
    "gemma3_27b": "medium",
    "qwen3_32b": "medium",
    "gpt_oss_120b": "strong",
    "mistral_large_3": "strong",
    "deepseek_v32": "strong",
}
FREEZE = "selection_accuracy_one_correct(unresolved->first)"


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def eb(ax, y, m, color, label=None):
    if not m or m.get("est") is None:
        return
    e, ci = m["est"], m.get("ci95") or [m["est"], m["est"]]
    ax.errorbar(
        e, y, xerr=[[e - ci[0]], [ci[1] - e]], fmt="o", color=color, ms=4, capsize=2, label=label
    )


def fz_dev(A, name):
    fz = json.loads(Path("results/tables/p12/frozen_p12.json").read_text())
    if name == "local_qwen7b":
        return None
    v = fz["models"][name]["frozen_variant"]
    return fz["models"][name]["dev_qualification"][v][FREEZE]


def fig01(A, out):
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    Q = A["qualification"]
    for i, n in enumerate(ORDER):
        v = Q[n]["frozen_variant"]
        eb(ax, i + 0.12, Q[n]["eval"][v][FREEZE], COL[TIER[n]], "eval" if i == 0 else None)
        d = fz_dev(A, n)
        if d:
            ax.plot(
                d["est"], i - 0.12, "x", color=COL[TIER[n]], ms=5, label="dev" if i == 0 else None
            )
    ax.set_yticks(range(len(ORDER)), [f"{LABEL[n]} [{Q[n]['frozen_variant']}]" for n in ORDER])
    ax.set_xlabel("selection accuracy on one-correct pairs (unresolved→first)")
    ax.set_title("Verifier qualification on identical frozen P11 pairs (x = dev, o = eval ±95% CI)")
    save(fig, out, "p12_fig01_verifier_qualification")


def fig02(A, out):
    fig, axs = plt.subplots(1, 3, figsize=(8.2, 2.8), sharey=True)
    Q = A["qualification"]
    for ax, (k, lab) in zip(
        axs,
        [
            ("harmful_selection_one_correct", "harmful selection (one-correct)"),
            ("resolved_rate", "resolved rate"),
            ("order_consistent_rate", "order-consistent rate"),
        ],
        strict=True,
    ):
        for i, n in enumerate(ORDER):
            v = Q[n]["frozen_variant"]
            eb(ax, i, Q[n]["eval"][v].get(k), COL[TIER[n]])
        ax.set_title(lab)
    axs[0].set_yticks(range(len(ORDER)), [LABEL[n] for n in ORDER])
    fig.suptitle("Eval-pair verifier behaviour (frozen variant)", y=1.03)
    save(fig, out, "p12_fig02_harm_resolution_consistency")


def pol_label(n):
    for k, v in LABEL.items():
        n = n.replace(f"[{k}]", f"[{v}]")
    return n


def fig03(A, out):
    S = A["policies_eval"]
    names = sorted(S, key=lambda n: S[n]["accuracy"]["est"] or 0)
    fig, ax = plt.subplots(figsize=(5.6, 0.22 * len(names) + 0.8))
    for i, n in enumerate(names):
        c = "#c0392b" if S[n]["mean_usd"] > 0 else "#2471a3"
        eb(ax, i, S[n]["accuracy"], c)
    ax.set_yticks(range(len(names)), [pol_label(n) for n in names], fontsize=7)
    ax.set_xlabel("end-to-end accuracy, p11_eval (n = 300); red = spends Bedrock $")
    ax.set_title("End-to-end accuracy by policy")
    save(fig, out, "p12_fig03_end_to_end_accuracy")


def scatter(A, out, xkey, xlabel, name, logx=False):
    S = A["policies_eval"]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    front = set(A["pareto"].get(name.split("_vs_")[-1], []))
    keep = ("AMTV[local_qwen7b]", "AMTV[gpt_oss_120b]", "strong_direct[mistral_large_3]")
    shown: set = set()
    for n, v in sorted(S.items(), key=lambda kv: (kv[0] not in front, kv[0])):
        y = v["accuracy"]["est"]
        if y is None or "_lenient" in n or n.startswith("oracle"):
            continue  # sensitivity rows and the evaluation-only oracle are not plotted
        x = v[xkey]
        c = "#c0392b" if v["mean_usd"] > 0 else "#2471a3"
        on = n in front
        ax.plot(x, y, "o", color=c, ms=5 if on else 3.5, mfc=c if on else "none")
        spot = (round(x, 6), round(y, 3))
        if (on or n in keep) and spot not in shown:
            shown.add(spot)
            dy = -8 if len(shown) % 2 else 3
            ax.annotate(
                pol_label(n), (x, y), fontsize=5.5, xytext=(4, dy), textcoords="offset points"
            )
    if logx:
        ax.set_xscale("symlog", linthresh=1e-4)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("accuracy (p11_eval, n = 300)")
    ax.set_title(
        "filled = Pareto frontier; red = uses Bedrock; oracle/sensitivity rows omitted",
        fontsize=7.5,
    )
    save(fig, out, f"p12_{name}")


def fig08(A, out):
    I = A["injection"]["by_verifier"]
    names = [n for n in ORDER if n in I]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    for i, n in enumerate(names):
        for dy, k, mk in ((-0.2, "L1", "s"), (0, "pooled", "o"), (0.2, "L2", "^")):
            m = I[n][f"placebo_controlled_degradation_{k}"]
            if m.get("est") is None:
                continue
            ax.errorbar(
                m["est"],
                i + dy,
                xerr=[[m["est"] - m["ci95"][0]], [m["ci95"][1] - m["est"]]],
                fmt=mk,
                color=COL[TIER[n]],
                ms=4,
                capsize=2,
                label=k if i == 0 else None,
            )
    b4 = A["injection"]["B4_placebo_controlled_degradation_pooled"]
    ax.axvline(b4["est"], ls="--", color="k", lw=0.8)
    ax.text(b4["est"], len(names) - 0.4, " B4 rewriting chain (pooled)", fontsize=6)
    ax.axvline(0, color="#999", lw=0.6)
    ax.set_yticks(range(len(names)), [LABEL[n] for n in names])
    ax.set_xlabel("placebo − F2 success (higher = more damage)")
    ax.legend(fontsize=6, frameon=False)
    ax.set_title("AMTV fault damage by verifier (placebo-controlled)")
    save(fig, out, "p12_fig08_injection_degradation")


def fig09(A, out):
    I = A["injection"]["by_verifier"]
    names = [n for n in ORDER if n in I]
    cells = [c for c in next(iter(I.values()))["cells"] if "/F2/" in c]
    fig, axs = plt.subplots(1, 2, figsize=(8.4, 3.0), sharey=True)
    for ax, k, t in (
        (axs[0], "recovery_given_A_wrong", "recovery | A′ wrong"),
        (axs[1], "harm_given_A_correct", "harm | A′ correct"),
    ):
        w = 0.8 / len(names)
        for j, n in enumerate(names):
            for i, c in enumerate(cells):
                m = I[n]["cells"][c][k]
                if m.get("est") is None:
                    continue
                ax.bar(i + j * w, m["est"], w, color=COL[TIER[n]], alpha=0.35 + 0.1 * j)
        ax.set_xticks([i + 0.4 for i in range(len(cells))], cells, fontsize=6.5)
        ax.set_title(t)
    axs[0].set_ylabel("rate")
    fig.suptitle(
        "Per-cell recovery and harm (bars: verifiers in order "
        + ", ".join(LABEL[n] for n in names)
        + ")",
        fontsize=7,
        y=1.04,
    )
    save(fig, out, "p12_fig09_injection_recovery_harm")


def fig10(A, out):
    H = A["primary"]
    holm = A["primary_holm"]
    rows = list(H.items()) + [(k, v) for k, v in A["H12_1"].items() if k.startswith("H12_1")]
    fig, ax = plt.subplots(figsize=(5.6, 0.32 * len(rows) + 0.6))
    for i, (k, m) in enumerate(rows):
        eb(ax, i, m, "#2471a3")
        ph = holm.get(k, A["H12_1_holm"].get(k))
        ax.text((m.get("ci95") or [0, 0])[1] + 0.01, i, f"p_holm={ph}", fontsize=6, va="center")
    ax.axvline(0, color="#999", lw=0.6)
    ax.set_yticks(range(len(rows)), [pol_label(k) for k, _ in rows], fontsize=6.5)
    ax.set_xlabel("paired difference (task-level), 95% bootstrap CI")
    ax.set_title("P12 frozen primary contrasts")
    save(fig, out, "p12_fig10_primary_contrasts")


def tables(A, out):
    L = ["# P12 tables (generated from results/tables/p12/p12_analysis.json)\n"]
    Q = A["qualification"]

    def f(m):
        if not m or m.get("est") is None:
            return "—"
        return f"{m['est']:.3f} [{m['ci95'][0]:.3f}, {m['ci95'][1]:.3f}] (n={m['n']})"

    L.append("## Verifier qualification (eval, frozen variant)\n")
    L.append(
        "| Verifier | Variant | One-correct acc. (unresolved→first) | Strict | Harmful | Resolved | Order-consistent | P(first position) |"
    )
    L.append("|---|---|---|---|---|---|---|---|")
    for n in ORDER:
        v = Q[n]["frozen_variant"]
        e = Q[n]["eval"][v]
        L.append(
            f"| {LABEL[n]} | {v} | {f(e[FREEZE])} | {f(Q[n]['eval_strict_accuracy'][v])} | "
            f"{f(e['harmful_selection_one_correct'])} | {f(e['resolved_rate'])} | "
            f"{f(e.get('order_consistent_rate'))} | {e.get('P_first_position_chosen', '—')} |"
        )
    L.append("\n## End-to-end policies (p11_eval, n = 300)\n")
    L.append(
        "| Policy | Accuracy | Local calls | Bedrock calls | Local tok | Bedrock tok | Bedrock $/task | Bedrock latency ms/task |"
    )
    L.append("|---|---|---:|---:|---:|---:|---:|---:|")
    S = A["policies_eval"]
    for n in sorted(S, key=lambda n: -(S[n]["accuracy"]["est"] or 0)):
        v = S[n]
        L.append(
            f"| {pol_label(n)} | {f(v['accuracy'])} | {v['mean_local_calls']:.2f} | "
            f"{v['mean_cloud_calls']:.2f} | {v['mean_local_tok']:.0f} | {v['mean_cloud_tok']:.0f} | "
            f"{v['mean_usd']:.5f} | {v['mean_lat_ms']:.0f} |"
        )
    L.append("\n## Frozen primary contrasts\n")
    L.append("| Contrast | Estimate | p (sign-flip) | p (Holm) |")
    L.append("|---|---|---:|---:|")
    for k, m in A["primary"].items():
        L.append(f"| {k} | {f(m)} | {m['p_two_sided']} | {A['primary_holm'][k]} |")
    for k, m in A["H12_1"].items():
        L.append(
            f"| {pol_label(k)} | {f(m)} | {m['p_two_sided']} | {A['H12_1_holm'].get(k, 'exploratory')} |"
        )
    (out / "tables_p12.md").write_text("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="paper/figures/p12")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    A = json.loads(SRC.read_text())
    fig01(A, out)
    fig02(A, out)
    fig03(A, out)
    scatter(A, out, "mean_usd", "Bedrock $ per task", "fig04_accuracy_vs_usd", logx=True)
    S = A["policies_eval"]
    for v in S.values():
        v["_calls"] = v["mean_local_calls"] + v["mean_cloud_calls"]
    scatter(
        A,
        out,
        "mean_cloud_calls",
        "Bedrock calls per task (local calls not equivalent)",
        "fig05_accuracy_vs_cloud_calls",
    )
    scatter(
        A,
        out,
        "mean_cloud_tok",
        "Bedrock tokens per task",
        "fig06_accuracy_vs_cloud_tokens",
        logx=True,
    )
    scatter(
        A,
        out,
        "mean_lat_ms",
        "Bedrock latency per task (ms)",
        "fig07_accuracy_vs_latency",
        logx=True,
    )
    fig08(A, out)
    fig09(A, out)
    fig10(A, out)
    tables(A, out)
    vals = {
        "primary": A["primary"],
        "primary_holm": A["primary_holm"],
        "H12_1": A["H12_1"],
        "H12_1_holm": A["H12_1_holm"],
        "decision": A["decision"],
        "frozen_sha256": A["frozen_sha256"],
    }
    (out / "values_p12.json").write_text(json.dumps(vals, indent=1, sort_keys=True))
    print("figures:", sorted(p.name for p in out.glob("*.png")))


if __name__ == "__main__":
    main()
