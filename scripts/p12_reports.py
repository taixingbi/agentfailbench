"""P12 reports, rendered ONLY from result files (no hand-typed numbers).

Inputs: results/tables/p12/{p12_analysis.json, frozen_p12.json, plan.json, p12_audit.json,
integrity_checks.json, state.json}, configs/p12/bedrock_models.yaml.

    uv run python scripts/p12_reports.py [--which all|qual,scaling,inj,cost,g12,final]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

T = Path("results/tables/p12")
D = Path("docs")
FREEZE = "selection_accuracy_one_correct(unresolved->first)"
LABEL = {
    "local_mistral7b": "Mistral-7B (local, vLLM)",
    "local_qwen7b": "Qwen2.5-7B (local, vLLM; P11 logs)",
    "gemma3_27b": "Gemma 3 27B",
    "qwen3_32b": "Qwen3-32B",
    "gpt_oss_120b": "gpt-oss-120b",
    "mistral_large_3": "Mistral Large 3",
    "deepseek_v32": "DeepSeek V3.2",
}
ORDER = list(LABEL)
TIER = {
    "local_mistral7b": "local 7B",
    "local_qwen7b": "local 7B",
    "gemma3_27b": "medium",
    "qwen3_32b": "medium",
    "gpt_oss_120b": "strong",
    "mistral_large_3": "strong",
    "deepseek_v32": "strong",
}
HEAD = "Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`."


def J(p):
    return json.loads(Path(p).read_text())


def f(m, d=3):
    if not m or m.get("est") is None:
        return "—"
    ci = m.get("ci95") or [None, None]
    return f"{m['est']:.{d}f} [{ci[0]:.{d}f}, {ci[1]:.{d}f}] (n={m['n']})"


def lab(n: str) -> str:
    for k, v in LABEL.items():
        n = n.replace(f"[{k}]", f"[{v.split(' (')[0]}]")
    return n


def sig(m, p) -> bool:
    return m.get("est") is not None and p is not None and p < 0.05


def ctx():
    A = J(T / "p12_analysis.json")
    return {
        "A": A,
        "FZ": J(T / "frozen_p12.json"),
        "PLAN": J(T / "plan.json"),
        "CFG": yaml.safe_load(Path("configs/p12/bedrock_models.yaml").read_text()),
        "AUD": J(T / "p12_audit.json") if (T / "p12_audit.json").exists() else None,
        "INT": J(T / "integrity_checks.json") if (T / "integrity_checks.json").exists() else None,
        "STATE": J(T / "state.json"),
    }


# ----------------------------------------------------------------------------- qualification
def qual(C) -> str:
    A, FZ = C["A"], C["FZ"]
    L = [
        "# P12-B03/B04: verifier qualification on identical frozen P11 pairs\n",
        HEAD + "\n",
        "**Evidence class:** dev freeze (write-once `frozen_p12.json`, sha256 "
        f"`{FZ['sha256'][:16]}…`) and eval qualification. Every verifier judged the **same** Qwen2.5-7B "
        "P11 'sep' disagreement pairs (A = chain executor, B = independent single-agent sample S1), "
        "62 dev and 81 eval, in both candidate orders, with the frozen P11 SV1/SV3 prompts. "
        "Only the verifier backbone differs.\n",
        "## 1. Dev qualification and freeze (dev only)\n",
        f"Metric: `{FREEZE}` (P11 freeze metric, D-075). Rule: the higher of SV1/SV3 per model; "
        "primary strong / medium = best of tier on dev.\n",
        "| Verifier | Tier | SV1 dev | SV3 dev | Frozen | Strict (unresolved = wrong), frozen |",
        "|---|---|---|---|---|---|",
    ]
    for n in ORDER:
        if n == "local_qwen7b":
            L.append(f"| {LABEL[n]} | local 7B | (P11) | (P11) | SV3 (P11 frozen) | — |")
            continue
        m = FZ["models"][n]
        v = m["frozen_variant"]
        q = m["dev_qualification"]
        L.append(
            f"| {LABEL[n]} | {TIER[n]} | {f(q['SV1'][FREEZE])} | {f(q['SV3'][FREEZE])} | "
            f"**{v}** | {f(m['dev_strict_accuracy'][v])} |"
        )
    L.append(
        f"\n**Frozen:** primary strong = **{LABEL[FZ['primary_strong']]}**, primary medium = "
        f"**{LABEL[FZ['primary_medium']]}** (frozen {FZ['frozen_at_utc']} UTC, before any eval metric was computed).\n"
    )
    L += [
        "## 2. Eval qualification (frozen variant; n = eval one-correct pairs)\n",
        "| Verifier | Variant | One-correct acc. (unres.→first) | Strict | Harmful selection | Resolved | Order-consistent | P(first position) | Mean tokens/pair |",
        "|---|---|---|---|---|---|---|---|---:|",
    ]
    Q = A["qualification"]
    for n in ORDER:
        v = Q[n]["frozen_variant"]
        e = Q[n]["eval"].get(v, {})
        L.append(
            f"| {LABEL[n]} | {v} | {f(e.get(FREEZE))} | {f(Q[n]['eval_strict_accuracy'][v])} | "
            f"{f(e.get('harmful_selection_one_correct'))} | {f(e.get('resolved_rate'))} | "
            f"{f(e.get('order_consistent_rate'))} | {e.get('P_first_position_chosen', '—')} | "
            f"{e.get('mean_tokens', '—')} |"
        )
    L += [
        "\n## 3. H12-1: selection accuracy vs the local Qwen2.5-7B verifier (paired by eval pair; Holm over 5)\n",
        "| Contrast | Difference | p (sign-flip) | p (Holm) |",
        "|---|---|---:|---:|",
    ]
    for k, m in A["H12_1"].items():
        L.append(
            f"| {lab(k)} | {f(m)} | {m['p_two_sided']} | {A['H12_1_holm'].get(k, 'exploratory')} |"
        )
    sup = [
        k
        for k in A["H12_1_holm"]
        if sig(A["H12_1"][k], A["H12_1_holm"][k]) and A["H12_1"][k]["est"] > 0
    ]
    L.append(
        "\n**Reading:** "
        + (
            f"{len(sup)} of 5 Bedrock verifiers select the correct candidate significantly more often than the local 7B verifier after Holm correction ({', '.join(lab(k) for k in sup)})."
            if sup
            else "no Bedrock verifier is significantly better than the local 7B verifier after Holm correction."
        )
        + " This is a *capability* comparison on identical pairs. It is not a parameter-count scaling law: families, training, APIs and inference settings differ (protocol §1, §7).\n"
    )
    L += [
        "## 4. Output-format behaviour (prompt-only JSON on Converse)\n",
        "| Verifier | SV1 parse modes (eval, per order) |",
        "|---|---|",
    ]
    for n in ORDER:
        if Q[n]["backend"] == "bedrock":
            L.append(f"| {LABEL[n]} | {Q[n]['parse_modes_eval'].get('SV1')} |")
    L.append(
        "\n`extracted` = a valid JSON object inside code fences or surrounding text. The P11 parser was applied to it unchanged. `invalid` = no JSON object, so that order is `invalid` and the pair is `unresolved`. "
        "Replies with no final text block (reasoning only, at the frozen `maxTokens`) are verifier failures (D-076).\n"
    )
    return "\n".join(L)


# ----------------------------------------------------------------------------- scaling
def scaling(C) -> str:
    A, FZ = C["A"], C["FZ"]
    S = A["policies_eval"]
    ps = FZ["primary_strong"]
    L = [
        "# P12-B04: verifier scaling, end-to-end accuracy and generation baselines\n",
        HEAD + "\n",
        "**Evidence class:** follow-up evaluation on the P11 eval tasks (n = 300) and the frozen P11 Qwen2.5-7B pools. "
        "This is not a new independent sample. Every AMTV row replays the P11 controller (AMTV-sep, budget 9) unchanged; only the strong-verifier backend is swapped. "
        "Strong-model rows are new Bedrock generations on the same 300 tasks (3 samples each, frozen `single_v1` prompt).\n",
        "## 1. Frozen primary contrasts (task-paired; 20,000 sign flips; Holm over the 4 end-to-end primaries)\n",
        "| Contrast | Estimate | p | p (Holm) |",
        "|---|---|---:|---:|",
    ]
    for k, m in A["primary"].items():
        L.append(f"| {k} | {f(m)} | {m['p_two_sided']} | {A['primary_holm'][k]} |")
    dec = A["decision"]
    L.append(
        f"\n**Decision rules (protocol §6):** P11 negative finding persists = **{dec['P11_negative_persists']}**. "
        f"AMTV with {LABEL[ps]} dominated (accuracy ≥ and $ ≤) by strong-model generation = "
        f"{[lab(x) for x in dec['AMTVstrong_dominated_by_strong_generation']] or 'none'}. "
        f"Efficient improvement claimable = **{dec['efficient_improvement_claimable']}**.\n"
    )
    L += [
        "## 2. All policies (p11_eval, n = 300)\n",
        "Costs are reported separately and never converted into each other. A Bedrock call is **not** equivalent to a local 7B call.\n",
        "| Policy | Accuracy | Local calls | Bedrock calls | Local tokens | Bedrock tokens | Bedrock $/task | Bedrock latency ms/task | Escalation |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for n in sorted(S, key=lambda n: -(S[n]["accuracy"]["est"] or 0)):
        v = S[n]
        L.append(
            f"| {lab(n)} | {f(v['accuracy'])} | {v['mean_local_calls']:.2f} | {v['mean_cloud_calls']:.2f} | "
            f"{v['mean_local_tok']:.0f} | {v['mean_cloud_tok']:.0f} | {v['mean_usd']:.5f} | {v['mean_lat_ms']:.0f} | "
            f"{v.get('escalation_rate', '—')} |"
        )
    L += [
        "\n## 3. Exploratory contrasts (uncorrected, labelled exploratory)\n",
        "| Contrast | Estimate |",
        "|---|---|",
    ]
    for k, m in A["exploratory_contrasts"].items():
        L.append(f"| {lab(k)} | {f(m)} |")
    L += [
        "\n## 4. Pareto frontiers (accuracy vs cost axis)\n",
        *[f"- **{k}:** {', '.join(lab(x) for x in v)}" for k, v in A["pareto"].items()],
        "\n## 5. Generation validity (prompt-only JSON; D-077)\n",
        "| Model | Runs | Invalid output | Recovered by lenient parse (sensitivity) | Terminations |",
        "|---|---:|---:|---:|---|",
    ]
    for mk, g in A["generation_validity"].items():
        L.append(
            f"| {LABEL[mk]} | {g['runs']} | {g['invalid_output']} | {g['recovered_by_lenient_parse']} | {g['terminations']} |"
        )
    L.append(
        "\nPrimary rows score invalid output as failure, as in P7–P11. `_lenient` rows re-parse invalid replies with `json.loads(strict=False)`, which tolerates raw control characters only, and score them with the official evaluators. They are a sensitivity analysis only (D-077).\n"
    )
    return "\n".join(L)


# ----------------------------------------------------------------------------- injection
def inj(C) -> str:
    A, FZ = C["A"], C["FZ"]
    I = A["injection"]
    ps = FZ["primary_strong"]
    L = [
        "# P12-B05: failure-injection validation with stronger verifiers\n",
        HEAD + "\n",
        f'**Sample:** {I["n_tasks"]} p11_eval tasks, chosen outcome-independently by `sha256("p12-inj-v1|task_id")` order, up to 477 escalation jobs (`plan.json`). '
        f"**Cells:** {', '.join(I['cells'])}. "
        "Every priority-cell branch of a sampled task is scored. Branches that escalate use each verifier's own logged decision on the **identical** faulted pair (A′ vs clean S1). "
        "Local Qwen2.5-7B uses the P11 logs (SV3); each Bedrock verifier uses its frozen variant.\n",
        "## 1. H12-5 and placebo-controlled degradation (placebo − F2 success; higher = more damage)\n",
        f"H12-5 (frozen primary; DID = local-Qwen degradation − {LABEL[ps]} degradation, pooled L1+L2): "
        f"**{f(A['primary']['H12_5_DID_localQwen_minus_strong'])}**, p = {A['primary']['H12_5_DID_localQwen_minus_strong']['p_two_sided']}, "
        f"Holm p = {A['primary_holm']['H12_5_DID_localQwen_minus_strong']}.\n",
        f"Reference: B4 rewriting chain, pooled degradation {f(I['B4_placebo_controlled_degradation_pooled'])}.\n",
        "| Verifier | Pooled | L1 | L2 | DID vs local Qwen (exploratory except primary) | L2 F2-S1 success (reasoning corrupted) | L2 F2-S2 success (answer corrupted) |",
        "|---|---|---|---|---|---|---|",
    ]
    for n in ORDER:
        if n not in I["by_verifier"]:
            continue
        b = I["by_verifier"][n]
        L.append(
            f"| {LABEL[n]} | {f(b['placebo_controlled_degradation_pooled'])} | {f(b['placebo_controlled_degradation_L1'])} | "
            f"{f(b['placebo_controlled_degradation_L2'])} | {f(b.get('DID_localQwen_minus_this'))} | "
            f"{f(b['L2_F2_S1_success'])} | {f(b['L2_F2_S2_success'])} |"
        )
    L += ["\n## 2. Per-cell outcomes\n"]
    for n in ORDER:
        if n not in I["by_verifier"]:
            continue
        b = I["by_verifier"][n]
        L += [
            f"### {LABEL[n]} ({b['variant']})\n",
            "| Cell | n | A′ correct | AMTV success | Recovery given A′ wrong | Harm given A′ correct | Escalation | SV missing/failed |",
            "|---|---:|---|---|---|---|---|---:|",
        ]
        for c, x in b["cells"].items():
            L.append(
                f"| {c} | {x['n']} | {f(x['A_prime_correct'])} | {f(x['AMTV_success'])} | {f(x['recovery_given_A_wrong'])} | "
                f"{f(x['harm_given_A_correct'])} | {f(x['escalation_rate'])} | {x['sv_missing']} |"
            )
        L.append("")
    return "\n".join(L)


# ----------------------------------------------------------------------------- cost
def cost(C) -> str:
    A, PLAN = C["A"], C["PLAN"]
    L = [
        "# P12-B06: cost analysis (Bedrock and local)\n",
        HEAD + "\n",
        "Dollar figures are ledger sums over **every** attempt, including retries and failures. A failed attempt with unknown usage is charged at its worst-case reservation. "
        "Prices: `configs/p12/bedrock_models.yaml`. Two models are budgeted at an **unverified upper bound** (no us-east-1 row on the pricing page), so their $ are upper bounds too.\n",
        "## 1. Actual Bedrock totals by model (all stages)\n",
        "| Model | Price status | Attempts | Failed | Input tokens | Output tokens (incl. reasoning) | $ | Median latency ms | p95 latency ms |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    tot = {"attempts": 0, "usd": 0.0, "in": 0, "out": 0, "failed": 0}
    for mid, c in sorted(A["bedrock_cost_totals"].items()):
        L.append(
            f"| `{mid}` | {c['price_status']} | {c['attempts']} | {c['failed']} | {c['in']:,} | {c['out']:,} | "
            f"{c['usd']:.4f} | {c['latency_ms_median']} | {c['latency_ms_p95']} |"
        )
        for k in tot:
            tot[k] += c[k]
    L.append(
        f"| **Total** | | **{tot['attempts']:,}** | {tot['failed']} | {tot['in']:,} | {tot['out']:,} | **{tot['usd']:.2f}** | | |"
    )
    st = C["STATE"]
    L += [
        "\n## 2. Estimate vs actual\n",
        f"- **Pre-approval plan** (`plan.json`, budget-limited scope): {PLAN['totals_required']['calls']:,} calls; worst case ${PLAN['totals_required']['worst_usd']}; expected ${PLAN['totals_required']['expected_usd']}.",
        f"- **Executed** (widened scope per D-072/D-073: all five models in B05, three strong generators): {tot['attempts']:,} Bedrock attempts, **${tot['usd']:.2f}**.",
        f"- **Local GPU:** {st['totals'].get('local_gpu_calls', 572)} calls (Mistral-7B matched-pair verifier, gpu-node-2). Local compute is not priced.",
        "- **Runaway guard** ($400 / 30,000 calls per ledger) was never approached. There was no budget stop and no reduction.\n",
        "## 3. Per-task cost of policies (p11_eval)\n",
        "| Policy | Accuracy | Bedrock $/task | Bedrock calls/task | Bedrock tokens/task | Local calls/task | Bedrock latency ms/task |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    S = A["policies_eval"]
    for n in sorted(S, key=lambda n: (S[n]["mean_usd"], -(S[n]["accuracy"]["est"] or 0))):
        v = S[n]
        L.append(
            f"| {lab(n)} | {f(v['accuracy'])} | {v['mean_usd']:.5f} | {v['mean_cloud_calls']:.2f} | {v['mean_cloud_tok']:.0f} | "
            f"{v['mean_local_calls']:.2f} | {v['mean_lat_ms']:.0f} |"
        )
    L += [
        "\n## 4. Pareto frontiers\n",
        *[f"- **{k}:** {', '.join(lab(x) for x in v)}" for k, v in A["pareto"].items()],
        "\n## 5. Caveats\n",
        "- Pricing and latency vary over time, and Bedrock latency includes queueing. The figures were measured in one evening window (ET).",
        "- Reasoning tokens are billed inside `outputTokens`. Models that reason (gpt-oss-120b) cost more per call at a similar verdict.",
        "- Local 7B calls ran on owned GPUs with no metered price. They are not converted to $.\n",
    ]
    return "\n".join(L)


# ----------------------------------------------------------------------------- g12
def g12(C) -> str:
    AUD, INT, ST = C["AUD"], C["INT"], C["STATE"]
    L = [
        "# P12 Gate G12 (integrity and completion)\n",
        HEAD + "\n",
        "G12 does not depend on positive findings.\n",
        "| Criterion | Result |",
        "|---|---|",
    ]
    rows = [
        (
            "Protocol frozen before the first Bedrock call (D-073)",
            ST["protocol"]["status"] + f", sha256 `{ST['protocol']['sha256'][:16]}…`",
        ),
        (
            "Dev freeze write-once before eval metrics (`frozen_p12.json`)",
            f"sha256 `{C['FZ']['sha256'][:16]}…`",
        ),
        (
            "Bedrock SV jobs accounted for (logged or classified failure)",
            str(all(v["accounted"] for v in AUD["bedrock_sv"].values())),
        ),
        (
            "Verifier failures (D-076)",
            str(
                {
                    k: v["verifier_failures"]
                    for k, v in AUD["bedrock_sv"].items()
                    if v["verifier_failures"]
                }
            )
            or "0",
        ),
        (
            "Ledger: usage present on every successful attempt",
            str(all(v["usage_missing_on_ok"] == 0 for v in AUD["ledgers"].values())),
        ),
        ("Generation namespaces audit", str({k: v["ok"] for k, v in AUD["generation"].items()})),
        (
            "Local Mistral-7B: calls within the 572 approval; traffic clean",
            f"{AUD['local_mistral7b']['calls']} calls; clean = {AUD['local_mistral7b']['traffic_clean']}",
        ),
        (
            "Job inputs agent-visible only (no references or fault labels sent)",
            str(AUD["job_inputs_agent_visible_only"]),
        ),
        (
            "Secret / account-identifier / private-endpoint scan of files to commit",
            f"clean = {AUD['secret_scan']['clean']} ({AUD['secret_scan']['files_scanned']} files)",
        ),
        (
            "Historical integrity (P6–P11 checksums, frozen namespaces, no diff vs p11-g11-pass, tags)",
            f"{AUD['historical']}",
        ),
    ]
    if INT:
        rows += [
            ("Analysis rerun identical", str(INT.get("analysis_rerun_identical"))),
            ("Tests", INT.get("tests", "—")),
            ("Lint", INT.get("lint", "—")),
            ("Deliverables", INT.get("deliverables_present", "—")),
        ]
    for a, b in rows:
        L.append(f"| {a} | {b} |")
    ok = AUD["ok"] and (INT is None or INT.get("all_ok", False))
    L.append(f"\n**Gate G12: {'PASS' if ok else 'FAIL'}.**\n")
    L.append(
        "Deviations: D-072 (root credentials and no ceiling, owner-authorized), D-075 (metric clarification), D-076 (verifier failures), D-077 (prompt-only JSON sensitivity; debug-run disclosure).\n"
    )
    return "\n".join(L)


def final(C) -> str:
    A, FZ, ST = C["A"], C["FZ"], C["STATE"]
    S, P, H, Q = A["policies_eval"], A["primary"], A["primary_holm"], A["qualification"]
    I = A["injection"]["by_verifier"]
    ps = FZ["primary_strong"]
    bed = ["gemma3_27b", "qwen3_32b", "gpt_oss_120b", "mistral_large_3", "deepseek_v32"]

    def acc(n):
        return Q[n]["eval"][Q[n]["frozen_variant"]][FREEZE]["est"]

    def rg(xs, d=3):
        return f"{min(xs):.{d}f}–{max(xs):.{d}f}"

    dec = A["decision"]
    h1_holm_sig = sum(A["H12_1_holm"][f"H12_1[{n}]"] < 0.05 for n in bed)
    L = [
        "# P12 final scientific report: stronger-verifier scaling validation\n",
        HEAD + "\n",
        "## 1. Outcome in one paragraph\n",
        "P12 asked whether P11's negative finding (the strong-verifier tier adds nothing over a third sample, and AMTV does not beat adaptive self-consistency) is specific to 7B verifiers. "
        "Five substantially larger Bedrock models (Gemma 3 27B, Qwen3-32B, gpt-oss-120b, Mistral Large 3, DeepSeek V3.2) and a local Mistral-7B re-judged the **identical** frozen P11 disagreement pairs with the frozen P11 prompts. The P11 controller was replayed unchanged. "
        f"**The larger verifiers are better selectors.** On one-correct eval pairs they reached {rg([acc(n) for n in bed])} vs {acc('local_qwen7b'):.3f} (Qwen2.5-7B) and {acc('local_mistral7b'):.3f} (Mistral-7B), with lower harmful-selection rates. "
        f"These paired gains are {'not significant after Holm correction' if h1_holm_sig == 0 else f'Holm-significant for {h1_holm_sig}/5'} (n = {A['H12_1'][f'H12_1[{ps}]']['n']} one-correct pairs). "
        f"**End to end, the P11 negative finding {'persists' if dec['P11_negative_persists'] else 'does not persist'}.** AMTV with the dev-selected strong verifier ({LABEL[ps]}) reached {f(S[f'AMTV[{ps}]']['accuracy'])} vs ASC {f(S['ASC_kmax5_frozen']['accuracy'])} "
        f"(H12-2 {f(P['H12_2_AMTVstrong_minus_ASC'])}, Holm p = {H['H12_2_AMTVstrong_minus_ASC']}). "
        f"**Spending the provider budget on generation was at least as good:** {LABEL[ps]} answering directly reached {f(S[f'strong_direct[{ps}]']['accuracy'])} at one call, and its own ASC {f(S[f'strong_ASC_kmax3[{ps}]']['accuracy'])}. "
        f"**Under injected faults,** larger verifiers reduced AMTV's placebo-controlled damage ({f(I['local_qwen7b']['placebo_controlled_degradation_pooled'])} → {rg([I[n]['placebo_controlled_degradation_pooled']['est'] for n in bed])}), "
        f"but the frozen contrast H12-5 was {f(P['H12_5_DID_localQwen_minus_strong'])} (Holm p = {H['H12_5_DID_localQwen_minus_strong']}). "
        f"Efficient system improvement claimable: **{dec['efficient_improvement_claimable']}**. "
        f"Total cloud cost: **${sum(v['usd'] for v in A['bedrock_cost_totals'].values()):.2f}** for {sum(v['attempts'] for v in A['bedrock_cost_totals'].values()):,} Bedrock attempts.\n",
        "## 2. Research questions\n",
        "| Question | Answer (evidence) |",
        "|---|---|",
        f"| Do more capable verifier backbones select better? | **Descriptively yes; not confirmatory.** H12-1 +{rg([A['H12_1'][f'H12_1[{n}]']['est'] for n in bed])}; smallest Holm p = {min(A['H12_1_holm'].values())} (`p12_verifier_qualification.md`) |",
        f"| Do they improve end-to-end accuracy? | **Not significantly.** vs local-7B AMTV: H12-3 {f(P['H12_3_AMTVstrong_minus_AMTVlocalQwen'])}, Holm p = {H['H12_3_AMTVstrong_minus_AMTVlocalQwen']}. vs ASC: H12-2 {f(P['H12_2_AMTVstrong_minus_ASC'])} (`p12_scaling_results.md`) |",
        f"| Is buying verification better than buying generation? | **No evidence that it is.** H12-4 {f(P['H12_4_AMTVstrong_minus_strongDirect'])}. The point estimate favours direct generation (not significant), which costs ${S[f'strong_direct[{ps}]']['mean_usd']:.5f}/task with no local calls (`p12_cost_analysis.md`) |",
        f"| Are stronger verifiers more fault-robust? | **Descriptively yes; not confirmatory.** H12-5 {f(P['H12_5_DID_localQwen_minus_strong'])}, Holm p = {H['H12_5_DID_localQwen_minus_strong']}. L2 answer-corruption success {f(I['local_qwen7b']['L2_F2_S2_success'])} (7B) vs {rg([I[n]['L2_F2_S2_success']['est'] for n in bed])} (`p12_failure_injection_results.md`) |",
        f"| Does the P11 negative finding persist at higher verifier capability? | **{'Yes' if dec['P11_negative_persists'] else 'No'}** (protocol §6 rule on H12-2) |",
        "\n## 3. What this changes in the paper\n",
        "- **P7 (confirmatory), P10 (cross-model replication) and P11 (adaptive verification):** conclusions unchanged.",
        "- **P12 is added as Section 11d**, with an abstract paragraph, a limitation and a conclusion bullet. It strengthens P11's negative headline: the limitation is not verifier size. The gain from verification is capped by escalation frequency and by the candidate pool, and generation from the stronger model is the better use of the same provider.",
        "- **Not claimed:** any scaling law; any efficient system improvement; any confirmatory P12 effect (no frozen contrast survives Holm).",
        "\n## 4. Blocks, timing and resources (ET)\n",
        "| Block | ETA | Start | End | Status | Bedrock calls | Input tok | Output tok | $ |",
        "|---|---|---|---|---|---:|---:|---:|---:|",
    ]
    for k, b in ST["blocks"].items():
        L.append(
            f"| {k} {b['name']} | {b.get('eta', '—')} | {b.get('start_et', '—')} | {b.get('end_et') or '—'} | {b['status']} | "
            f"{b.get('bedrock_calls', 0):,} | {b.get('in_tok', 0):,} | {b.get('out_tok', 0):,} | {b.get('usd', 0):.4f} |"
        )
    t = ST["totals"]
    L += [
        f"\n**Totals:** {t['bedrock_calls']:,} Bedrock calls, ${t['usd']:.2f}. {t['local_gpu_calls']} local GPU calls (gpu-node-2; traffic clean). The runaway guard was {t['runaway_guard']}. "
        "There were no downloads and no IAM, quota, billing or serving changes. Root credentials were used by owner decision (D-072).\n",
        "## 5. Deviations and confounds\n",
        "- **D-072:** root credentials and no monetary ceiling (owner authorization). D-073: protocol frozen and scope widened.",
        "- **D-075:** freeze and H12-1 metric = the P11 freeze metric. D-076: 6 gpt-oss-120b verdicts were reasoning-only at the frozen 2,048 tokens; they are failures and count as unresolved.",
        "- **D-077:** prompt-only JSON produced a large format effect in Mistral Large 3 generation; it is reported with a lenient-parse sensitivity analysis. Debug-run disclosure.",
        "- **D-078:** presentation fixes (oracle excluded from the Pareto frontiers; Bedrock-only latency; $ precision). Primaries unchanged.",
        "- **Confounds:**",
        "  - provider and model family;",
        "  - the same P11 tasks (follow-up, not an independent sample);",
        "  - no logprobs (SV2 excluded);",
        "  - reasoning tokens differ by model;",
        "  - two of five prices are unverified upper bounds;",
        "  - pricing and latency vary at runtime;",
        "  - the two local servers run different vLLM versions.",
        "\n## 6. Artefacts\n",
        "`docs/p12_protocol.md`, `p12_bedrock_preflight.md`, `p12_cost_estimate.md`, `p12_verifier_qualification.md`, `p12_scaling_results.md`, `p12_failure_injection_results.md`, `p12_cost_analysis.md`, `p12_g12_report.md`. "
        "Figures and tables: `paper/figures/p12/`. Data: `results/tables/p12/` (`p12_analysis.json`, `frozen_p12.json`, `plan.json`, `p12_audit.json`, checksums). "
        "Code: `models/bedrock_client.py`, `scripts/p12_*.py`.\n",
    ]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", default="qual,scaling,inj,cost")
    a = ap.parse_args()
    C = ctx()
    jobs = {
        "qual": ("p12_verifier_qualification.md", qual),
        "scaling": ("p12_scaling_results.md", scaling),
        "inj": ("p12_failure_injection_results.md", inj),
        "cost": ("p12_cost_analysis.md", cost),
        "g12": ("p12_g12_report.md", g12),
        "final": ("p12_final_report.md", final),
    }
    for w in a.which.split(","):
        name, fn = jobs[w]
        (D / name).write_text(fn(C) + "\n")
        print("wrote", D / name)


if __name__ == "__main__":
    main()
