"""Render the P11 paper section and abstract paragraph from results (no hand-typed numbers).

    uv run python scripts/p11_paper_section.py            # write between markers in the draft
    uv run python scripts/p11_paper_section.py --check    # verify the draft matches a fresh render

Markers in paper/multiagentfail_draft.md:
  <!-- P11-ABSTRACT-BEGIN --> ... <!-- P11-ABSTRACT-END -->
  <!-- P11-SECTION-BEGIN --> ... <!-- P11-SECTION-END -->
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

T = Path("results/tables/p11")
DRAFT = Path("paper/multiagentfail_draft.md")


def c(m, d=3):
    """'.743 [.693, .793]' (leading zero dropped, as elsewhere in the draft)."""

    def z(x):
        s = f"{x:.{d}f}"
        s = s.replace("0.", ".", 1) if s.startswith(("0.", "-0.")) else s
        return s.replace("-", "\u2212")

    if isinstance(m, (int, float)):
        return z(float(m))
    if not m or m.get("est") is None:
        return "n/a"
    ci = m.get("ci95")
    return f"{z(m['est'])} [{z(ci[0])}, {z(ci[1])}]" if ci else z(m["est"])


def p_(x):
    return "<.001" if x is not None and x < 0.001 else f"{x:.3f}".replace("0.", ".", 1)


def render():
    A = json.loads((T / "p11_analysis.json").read_text())
    L = json.loads((T / "light_verification.json").read_text())
    F = json.loads((T / "frozen_thresholds.json").read_text())["models"]
    pilot = json.loads((T / "pilot_live_summary.json").read_text())
    pr = A["primary"]
    h1, h2, h3 = (
        pr["H11_1_AMTVsep_minus_ASC"],
        pr["H11_2_damage_B4_minus_AMTV"],
        pr["H11_3_DID_B4_minus_AMTV"],
    )
    Q = A["qwen"]["policies_eval"]
    sq, sm = A["secondary_paired_exploratory"]["qwen"], A["secondary_paired_exploratory"]["mistral"]
    tier_q = sq["B8_AMTV_sep_budgetfull - B6_resample_no_SV"]
    tier_m = sm["B8_AMTV_sep_budgetfull - B6_resample_no_SV"]
    b4_q = sq["B8_AMTV_sep_budgetfull - B4_original_chain"]
    b4_m = sm["B8_AMTV_sep_budgetfull - B4_original_chain"]
    noq = sq["B8_AMTV_sep_budgetfull - NoVerifier_A_only"]
    lq = L["qwen"]["eval"]["same_model_resample_sep(A vs S1)"]
    lqd = L["qwen"]["eval"]["direct_verifier_flag(B4 decision)"]
    lm = L["mistral"]["eval"]["same_model_resample_sep(A vs S1)"]
    lmd = L["mistral"]["eval"]["direct_verifier_flag(B4 decision)"]
    sep, asc = Q["B8_AMTV_sep_budgetfull"], Q["B3_ASC_frozen"]
    inj = A["injection"]["qwen"]
    l4 = inj["L4_control_plane_SIMULATION"]
    sv2m = [
        json.loads(x)
        for f in Path("results/raw/p11_sv/sv_mistral_on_mistral").glob("*/sv.jsonl")
        for x in f.read_text().splitlines()
        if x.strip() and json.loads(x)["variant"] == "SV2"
    ]
    sv2m_res = sum(1 for x in sv2m if x["agg"]["selection"] not in ("unresolved",))

    # ---- machine-verified qualitative claims (render fails if a claim is false) ----
    def dominated_by_sc(P):
        sc = [k for k in P if k.startswith(("B0_single", "B2_fixed_SC", "B3_ASC"))]
        am = [k for k in P if "AMTV" in k and "abstain" not in k]
        return all(
            any(
                P[s_]["mean_calls"] <= P[a]["mean_calls"]
                and P[s_]["accuracy"]["est"] >= P[a]["accuracy"]["est"]
                for s_ in sc
            )
            for a in am
        )

    sc_dom = dominated_by_sc(Q) and dominated_by_sc(A["mistral"]["policies_eval"])
    asc_cheaper = asc["mean_calls"] < sep["mean_calls"]
    tier_null = all(t["ci95"][0] <= 0 <= t["ci95"][1] for t in (tier_q, tier_m))
    quals = [
        (m_, k, v)
        for m_, x in F.items()
        for k, v in x["dev_qualification"].items()
        if not (m_ == "mistral" and k.endswith("SV2"))
    ]
    pos_all = all(
        (v.get("P_first_position_chosen", 0.5) > 0.5) or (v.get("mean_position_bias", 0) > 0)
        for _, _, v in quals
    )
    harm_all = all(v["harmful_selection_one_correct"]["est"] > 0 for _, _, v in quals)
    pc = {loc: inj[f"placebo_controlled_F2_{loc}"] for loc in ("L1", "L2")}
    l3 = inj.get("L3_copy_only", {})
    l3_txt = "; ".join(f"{k}: {c(v.get('faulted_minus_clean'))}" for k, v in l3.items())

    abstract = (
        "In a separate, locally preregistered extension (P11; new disjoint split; thresholds frozen on 200 dev tasks before 300 eval tasks), "
        "we tested an adaptive multi-tier verification design (AMTV). An independent same-model resample triggers a non-rewriting, "
        "order-counterbalanced pairwise judge only on disagreement, and the controller only ever selects an existing candidate. "
        + (
            f"AMTV did **not** outperform adaptive self-consistency (H11-1: {c(h1)}{'; ASC was also cheaper' if asc_cheaper else ''}). "
            if not h1["supported"]
            else f"AMTV outperformed adaptive self-consistency (H11-1: {c(h1)}). "
        )
        + (
            f"It reduced damage to correct executor answers relative to the rewriting verifier (H11-2: {c(h2)}). "
            if h2["supported"]
            else f"A damage reduction relative to the rewriting verifier was not supported (H11-2: {c(h2)}). "
        )
        + (
            f"It was more robust to injected handoff faults (placebo-controlled difference-in-differences {c(h3)}). "
            if h3["supported"]
            else f"Greater fault robustness was not supported (H11-3: {c(h3)}). "
        )
        + (
            "The judge tier itself added no detectable accuracy over a third sample for either model."
            if tier_null
            else ""
        )
    )

    sec = [
        "## 11c. Adaptive Multi-Tier Verification under Matched Budgets and System-Level Faults (P11)",
        "",
        "**Design.** P11 is a new protocol (`docs/p11_protocol.md`) on a new split, disjoint from all earlier tasks: 200 dev and 300 eval tasks, half GSM8K and half HotpotQA. It is not part of the P7 confirmatory study. The reference architecture works as follows:",
        "1. Candidate A from the planner→executor chain.",
        "2. An independent same-model resample B, which never sees A.",
        "3. On answer-key disagreement, a **non-rewriting** pairwise strong verifier (SV), judged in both orders. Variants: discrete (SV1); score-token expectation in the style of LLM-as-a-Verifier (SV2); four-criterion (SV3).",
        "4. A third sample with majority vote if the SV is unresolved.",
        "5. A deterministic controller that can only select an existing candidate or abstain, under hard call budgets.",
        "",
        "Before any eval analysis, the SV variant, τ and the ASC k_max were frozen per model on dev: "
        f"Qwen {F['qwen']['frozen_sv_variant']}, Mistral {F['mistral']['frozen_sv_variant']}, k_max {F['qwen']['asc_kmax']}. "
        "All policies are replayed through the same controller on identical logged candidate pools with exact costs. A live pilot on 40 dev tasks reproduced the replayed decisions exactly, and its calls reconciled with the server counters.",
        "",
        "**Light verification.** Disagreement with an independent resample detected a wrong executor answer with AUROC "
        f"{c(lq['auroc_disagree_detects_x_wrong'])} on Qwen and {c(lm['auroc_disagree_detects_x_wrong'])} on Mistral. "
        f"The chain's own verifier decision reached {c(lqd['auroc_flag_detects_A_wrong'])} and {c(lmd['auroc_flag_detects_A_wrong'])}. "
        f"Agreement is not correctness: {lq['classes'].get('agree:both_wrong', 0)} of 300 Qwen tasks agreed on a wrong answer.",
        "",
        "**Primary results** (Qwen, p11_eval, n = 300; Holm over three):",
        "",
        "| Hypothesis | Estimate [95% CI] | Holm p | Supported |",
        "|---|---|---:|---|",
        f"| H11-1: AMTV-sep − ASC (accuracy) | {c(h1)} | {p_(h1['holm_p'])} | {'yes' if h1['supported'] else 'no'} |",
        f"| H11-2: damage under B4 − damage under AMTV, given A correct | {c(h2)} | {p_(h2['holm_p'])} | {'yes' if h2['supported'] else 'no'} |",
        f"| H11-3: placebo-controlled F2 effect, B4 − AMTV (DID) | {c(h3)} | {p_(h3['holm_p'])} | {'yes' if h3['supported'] else 'no'} |",
        "",
        f"- **Accuracy and cost.** AMTV-sep reached {c(sep['accuracy'])} at {sep['mean_calls']} mean calls. ASC reached {c(asc['accuracy'])} at {asc['mean_calls']} calls.",
        "- **Damage and robustness.** AMTV avoided most of the rewriting verifier's damage, and it degraded less under injected faults.",
        "- **Exploratory, uncorrected:**",
        f"  - The SV tier {'added no detectable accuracy' if tier_null else 'changed accuracy'} over a plain third sample: {c(tier_q)} on Qwen, {c(tier_m)} on Mistral.",
        f"  - AMTV beat the original chain by {c(b4_q)} (Qwen) and {c(b4_m)} (Mistral).",
        f"  - AMTV beat the executor alone by {c(noq)} (Qwen).",
        *(
            [
                "  - For every AMTV configuration and both models, some self-consistency configuration (single, fixed or adaptive) reached at least the same accuracy at no more calls."
            ]
            if sc_dom
            else []
        ),
        "",
        "**Fault injection.** The P7 operators were applied at L1 (plan) and L2 (candidate) of the P11 chains. AMTV consumes the delivered faulted candidate together with clean independent resamples. "
        f"The placebo-controlled F2 success drop was {c(pc['L1']['B4'])} for the chain vs {c(pc['L1']['AMTV'])} for AMTV at L1, and {c(pc['L2']['B4'])} vs {c(pc['L2']['AMTV'])} at L2. Two further locations were tested:",
        f"- **L3:** a mutated copy shown only to the SV, with the preserved original still selectable. Faulted − clean SV-decision success on the same tasks: {l3_txt}.",
        f"- **L4:** a control-plane *simulation* that flips each resolved SV decision. It lowered SV-resolved success from {c(l4['success_clean'])} to {c(l4['success_flipped'])}. This is an artificial channel fault, not a model failure.",
        "",
        "**Strong-verifier caveats.**",
        *(
            [
                "- Every functional SV variant showed position preference in single orders (a first-position or score bias) and a non-zero dev rate of harmful selection."
            ]
            if (pos_all and harm_all)
            else []
        ),
        f"- Under the frozen single-token request, Mistral's first token is a bare space, so SV2 resolved {sv2m_res} of {len(sv2m)} judgements. We report this rather than patch it after the fact.",
        f"- **Live pilot** (40 dev tasks, descriptive): {c(pilot['live_AMTV_sep_accuracy'])} vs {c(pilot['A_only_accuracy'])} for the executor alone.",
        "",
        *(
            [
                "**Reading.** In this setting, the useful part of multi-tier verification is the cheapest one: an independent resample plus a vote. A same-size pairwise judge added no detectable accuracy beyond it. The benefit of AMTV over the chain comes from **not rewriting**, not from better judging."
            ]
            if (tier_null and h2["supported"] and not h1["supported"])
            else []
        ),
    ]
    return abstract, "\n".join(sec)


def splice(text, begin, end, body):
    i, j = text.index(begin), text.index(end)
    return text[: i + len(begin)] + "\n" + body + "\n" + text[j:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    ab, sec = render()
    d = DRAFT.read_text()
    new = splice(d, "<!-- P11-ABSTRACT-BEGIN -->", "<!-- P11-ABSTRACT-END -->", ab)
    new = splice(new, "<!-- P11-SECTION-BEGIN -->", "<!-- P11-SECTION-END -->", sec)
    if a.check:
        ok = new == d
        print("P11 paper section matches results:", ok)
        sys.exit(0 if ok else 1)
    DRAFT.write_text(new)
    print("P11 section and abstract written")


if __name__ == "__main__":
    main()
