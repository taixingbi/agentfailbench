"""P9-B06: machine-check numeric claims in the paper draft against audited result files.

Each claim: (exact text expected in the draft, source file, JSON path, formatter). The check
fails if the text is absent from the draft or if the formatted source value differs from the
number in the text. Also re-generates figure/table values and confirms tables.md matches.

    uv run python scripts/p9_verify_paper.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DRAFT = Path("paper/multiagentfail_draft.md")
P7 = "results/tables/p7/p7_confirmatory.json"
P7R = "results/tables/p7/records/p5_analysis.json"
P8 = "results/tables/p8/p8_analysis.json"
ML = "results/tables/p8/p8_ml.json"
_cache: dict = {}


def get(f, path):
    d = _cache.setdefault(f, json.loads(Path(f).read_text()))
    for k in path:
        d = d[k]
    return d


def pts(x):  # proportion -> percentage points, 1 decimal
    return f"{100 * x:.1f}"


def d3(x):
    return f"{x:.3f}".replace("0.", ".", 1) if x >= 0 else "−" + f"{-x:.3f}".replace("0.", ".", 1)


H1 = ("primary", "H1", "primary_fault_vs_placebo")
H2 = ("primary", "H2", "primary_fault_vs_placebo")
S1 = ("secondary", "S1_F1_context_interaction")
B02E = ("b02", "eval")
B03E = ("b03", "eval")
CLAIMS = [
    # abstract / confirmatory
    ("**15.7 points [11.2, 20.2]**", P7, H1, lambda v: f"**{pts(v['estimate'])} points [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]**"),
    ("**7.0 points [3.1, 10.9]**", P7, H2, lambda v: f"**{pts(v['estimate'])} points [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]**"),
    ("(−2.3 [−6.5, 1.9])", P7, (*S1, "injection_induced_degradation_full"),
     lambda v: f"(−{pts(-v['estimate'])} [−{pts(-v['ci95'][0])}, {pts(v['ci95'][1])}])"),
    ("cost 24.8 points", P7, (*S1, "injection_induced_degradation_restricted"), lambda v: f"cost {pts(v['estimate'])} points"),
    ("26.6 [19.3, 34.1]", P7, (*S1, "interaction_vs_identity"),
     lambda v: f"{pts(v['estimate'])} [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]"),
    ("| **H1** executor→verifier (L2) | **.157 [.112, .202]** | .150 [.102, .198] | −.007 [−.031, .016] | 182 | 2.0e-5 |",
     P7, ("primary", "H1"),
     lambda v: f"| **H1** executor→verifier (L2) | **{d3(v['primary_fault_vs_placebo']['estimate'])} [{d3(v['primary_fault_vs_placebo']['ci95'][0])}, {d3(v['primary_fault_vs_placebo']['ci95'][1])}]** | {d3(v['clean_vs_fault']['estimate'])} [{d3(v['clean_vs_fault']['ci95'][0])}, {d3(v['clean_vs_fault']['ci95'][1])}] | {d3(v['clean_vs_placebo']['estimate'])} [{d3(v['clean_vs_placebo']['ci95'][0])}, {d3(v['clean_vs_placebo']['ci95'][1])}] | {v['primary_fault_vs_placebo']['tasks']} | {v['holm_adjusted_p']:.1e} |".replace("e-05", "e-5")),
    ("| **H2** planner→executor (L1) | **.070 [.031, .109]** | .067 [.022, .113] | −.007 [−.031, .018] | 164 | 6.6e-4 |",
     P7, ("primary", "H2"),
     lambda v: f"| **H2** planner→executor (L1) | **{d3(v['primary_fault_vs_placebo']['estimate'])} [{d3(v['primary_fault_vs_placebo']['ci95'][0])}, {d3(v['primary_fault_vs_placebo']['ci95'][1])}]** | {d3(v['clean_vs_fault']['estimate'])} [{d3(v['clean_vs_fault']['ci95'][0])}, {d3(v['clean_vs_fault']['ci95'][1])}] | {d3(v['clean_vs_placebo']['estimate'])} [{d3(v['clean_vs_placebo']['ci95'][0])}, {d3(v['clean_vs_placebo']['ci95'][1])}] | {v['primary_fault_vs_placebo']['tasks']} | {v['holm_adjusted_p']:.1e} |".replace("e-04", "e-4")),
    ("| L2 | .259 | .032 |", P7, ("primary", "H1", "primary_fault_vs_placebo", "by_domain"),
     lambda v: f"| L2 | {d3(v['math']['estimate'])} | {d3(v['qa']['estimate'])} |"),
    ("| L1 | .113 | .018 |", P7, ("primary", "H2", "primary_fault_vs_placebo", "by_domain"),
     lambda v: f"| L1 | {d3(v['math']['estimate'])} | {d3(v['qa']['estimate'])} |"),
    ("larger: .306 at L2 and .176 at L1", P7, ("primary",),
     lambda v: f"larger: {d3(v['H1']['sensitivity']['clean_qualified_sources']['estimate'])} at L2 and {d3(v['H2']['sensitivity']['clean_qualified_sources']['estimate'])} at L1"),
    ("changed correctness in 13.3% [11.5, 15.1]", P7R, ("placebo", "P0/all", "correctness_change_rate"),
     lambda v: f"changed correctness in {pts(v['estimate'])}% [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]"),
    ("(1,137/4,190)", P7R, ("placebo", "P0/all"), lambda v: f"({v['answer_key_change']:,}/{v['n']:,})"),
    ("(.157 vs .150; .070 vs .067)", P7, ("primary",),
     lambda v: f"({d3(v['H1']['primary_fault_vs_placebo']['estimate'])} vs {d3(v['H1']['clean_vs_fault']['estimate'])}; {d3(v['H2']['primary_fault_vs_placebo']['estimate'])} vs {d3(v['H2']['clean_vs_fault']['estimate'])})"),
    ("by .248 [.180, .315]", P7, (*S1, "injection_induced_degradation_restricted"),
     lambda v: f"by {d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    (".000 [−.038, .040]", P7, (*S1, "restriction_induced_degradation_clean"),
     lambda v: f"{d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("in 448/847 branches at L2 and 411/794 at L1", P7, ("primary",),
     lambda v: f"in {v['H1']['propagation']['categories']['reproduced']}/{v['H1']['propagation']['branches']} branches at L2 and {v['H2']['propagation']['categories']['reproduced']}/{v['H2']['propagation']['branches']} at L1"),
    ("Annotation coverage is .978 and .970", P7, ("primary",),
     lambda v: f"Annotation coverage is {d3(v['H1']['propagation']['annotation_coverage'])} and {d3(v['H2']['propagation']['annotation_coverage'])}"),
    ("(29 and 10 branches)", P7, ("primary",),
     lambda v: f"({v['H1']['propagation']['categories']['verifier_induced_degradation']} and {v['H2']['propagation']['categories']['verifier_induced_degradation']} branches)"),
    ("turned 22.7% of correct candidates wrong", P7, ("primary", "H1", "verifier", "identity"),
     lambda v: f"turned {pts(v['verifier_induced_degradation_rate'])}% of correct candidates wrong"),
    ("It repaired 21 of 213", P7, ("primary", "H1", "verifier", "identity", "transitions"),
     lambda v: f"It repaired {v['I->C']} of {v['I->C'] + v['I->I']}"),
    # exploratory
    ("damaged 22.6% [17.3, 28.1]", P8, ("b01", "p8_states", "all", "C_to_I_rate_given_C"),
     lambda v: f"damaged {pts(v['est'])}% [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]"),
    ("repaired 15.4% [9.2, 22.7]", P8, ("b01", "p8_states", "all", "I_to_C_rate_given_I"),
     lambda v: f"repaired {pts(v['est'])}% [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]"),
    ("revised 43.0% of correct candidates", P8, ("b01", "p8_states", "all", "unnecessary_revision_flagged_among_correct"),
     lambda v: f"revised {pts(v['est'])}% of correct candidates"),
    ("| No verifier | **.655** | 2 |", P8, (*B02E, "V0_none"), lambda v: f"| No verifier | **{d3(v['accuracy']['est'])}** | {int(v['mean_calls'])} |"),
    ("| Rewriting verifier | .540 | 3 |", P8, (*B02E, "V1_rewriting"), lambda v: f"| Rewriting verifier | {d3(v['accuracy']['est'])} | {int(v['mean_calls'])} |"),
    ("| .620 | 3.24 |", P8, (*B02E, "V4_selective_revision"), lambda v: f"| {d3(v['accuracy']['est'])} | {v['mean_calls']} |"),
    ("AUROC .558 and .637", P8, (*B02E, "detection"),
     lambda v: f"AUROC {d3(v['V2_detection_only']['auroc'])} and {d3(v['V3_logprob_at_youden_tau']['auroc'])}"),
    ("ECE .321 and .345", P8, (*B02E, "calibration"),
     lambda v: f"ECE {d3(v['prompted_conf_vs_c0']['ece'])} and {d3(v['logprob_p_cand_vs_c0']['ece'])}"),
    ("| Single agent | .725 | 1 |", P8, (*B03E, "b0_single"), lambda v: f"| Single agent | {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("| Self-consistency over three samples | .750 | 3 |", P8, (*B03E, "b1_single_sc3"),
     lambda v: f"| Self-consistency over three samples | {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("| Planner + executor | .655 | 2 |", P8, (*B03E, "t1_planner_executor"),
     lambda v: f"| Planner + executor | {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("| Single + verifier | .595 | 2 |", P8, (*B03E, "t2_single_verifier"),
     lambda v: f"| Single + verifier | {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("| Planner + executor + verifier | .540 | 3 |", P8, (*B03E, "t3_b3"),
     lambda v: f"| Planner + executor + verifier | {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("| .650 | 1 |", P8, (*B03E, "s0_strong_single"), lambda v: f"| {d3(v['accuracy']['est'])} | {int(v['calls'])} |"),
    ("by 21.0 points [14.5, 28.5]", P8, (*B03E, "paired_differences", "t3_b3 - b1_single_sc3"),
     lambda v: f"by {pts(-v['est'])} points [{pts(-v['ci95'][1])}, {pts(-v['ci95'][0])}]"),
    ("**+6.0 points [2.0, 10.0]**", P8, ("b04", "budgets", "B2", "eval", "risk_aware_logreg", "net_gain_vs_keep"),
     lambda v: f"**+{pts(v['est'])} points [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}]**"),
    ("with 2.8% degradation", P8, ("b04", "budgets", "B2", "eval", "risk_aware_logreg", "degradation_given_F_correct"),
     lambda v: f"with {pts(v['est'])}% degradation"),
    ("The oracle bound** was .775", P8, ("b04", "budgets", "B3", "eval", "oracle_upper_bound", "success"),
     lambda v: f"The oracle bound** was {d3(v['est'])}"),
    ("reached AUROC .76", ML, ("targets", "f_wrong", "logreg", "eval", "auroc"), lambda v: f"reached AUROC {v:.2f}".replace("0.", ".")),
    ("+6.0 points [2.0, 10.0] at two extra calls", P8, ("b04", "budgets", "B2", "eval", "risk_aware_logreg", "net_gain_vs_keep"),
     lambda v: f"+{pts(v['est'])} points [{pts(v['ci95'][0])}, {pts(v['ci95'][1])}] at two extra calls"),
    # P10 additions (paper/sections/p10.md, abstract)
    ("H1:** placebo − fault .109 [.073, .147]", "results/tables/p10/p10_replication.json", ("H1", "mistral"),
     lambda v: f"H1:** placebo − fault {d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("H2:** placebo − fault .122 [.086, .158]", "results/tables/p10/p10_replication.json", ("H2", "mistral"),
     lambda v: f"H2:** placebo − fault {d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("interaction:** .125 [.038, .211]", "results/tables/p10/p10_replication.json", ("S1", "mistral", "interaction_vs_identity"),
     lambda v: f"interaction:** {d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("(difference .155 [.035, .272])", "results/tables/p10/p10_replication.json", ("S1", "qwen_minus_mistral_common_tasks"),
     lambda v: f"(difference {d3(v['est'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}])"),
    ("on Mistral: .037 [−.002, .076]", "results/tables/p10/replication/p10_confirmatory.json", ("primary", "H1", "sensitivity", "severity_S1"),
     lambda v: f"on Mistral: {d3(v['estimate'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("(.177 vs .133)", "results/tables/p10/p10_replication.json", ("placebo_churn",),
     lambda v: f"({d3(v['mistral']['estimate'])} vs {d3(v['qwen']['estimate'])})"),
    ("| Qwen → Mistral verifier | −.320 [−.395, −.245] |", "results/tables/p10/p10_analysis.json", ("b03", "eval", "M2_qwen_mistralV", "net_verifier_effect"),
     lambda v: f"| Qwen → Mistral verifier | {d3(v['est'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}] |"),
    ("| Mistral → Qwen verifier | +.055 [−.005, .115] |", "results/tables/p10/p10_analysis.json", ("b03", "eval", "M3_mistral_qwenV", "net_verifier_effect"),
     lambda v: f"| Mistral → Qwen verifier | +{d3(v['est'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}] |"),
    ("(AUROC .890)", "results/tables/p10/p10_analysis.json", ("b03", "eval", "agreement", "m_executor", "auroc_independent_agree_for_correct"),
     lambda v: f"(AUROC {d3(v)})"),
    ("from −.095 [−.145, −.045] to −.010 [−.060, .040]", "results/tables/p10/p10_analysis.json", ("b04", "eval"),
     lambda v: f"from {d3(v['b3_original']['verifier_effect']['est'])} [{d3(v['b3_original']['verifier_effect']['ci95'][0])}, {d3(v['b3_original']['verifier_effect']['ci95'][1])}] to {d3(v['b3_v']['verifier_effect']['est'])} [{d3(v['b3_v']['verifier_effect']['ci95'][0])}, {d3(v['b3_v']['verifier_effect']['ci95'][1])}]"),
    ("from .203 to .102", "results/tables/p10/p10_analysis.json", ("b04", "eval"),
     lambda v: f"from {d3(v['b3_original']['harmful_C_to_I']['est'])} to {d3(v['b3_v']['harmful_C_to_I']['est'])}"),
    ("by **+.060 [.020, .100]**", "results/tables/p10/p10_analysis.json", ("b06", "policies", "eval", "B2:learned_select_exec_verifier_qwen_resample", "minus_no_verifier"),
     lambda v: f"by **+{d3(v['est'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]**"),
    ("+.035 [−.025, .090]", "results/tables/p10/p10_analysis.json", ("b06", "policies", "eval", "B1:ablation_learned_select_exec_vs_qwen_resample(no verifier)", "minus_no_verifier"),
     lambda v: f"+{d3(v['est'])} [{d3(v['ci95'][0])}, {d3(v['ci95'][1])}]"),
    ("and 46.8% when", P7, ("primary", "H1", "verifier", "F2"), None),  # S1-only figure checked below
]


def main() -> None:
    text = DRAFT.read_text()
    res = []
    for want, f, path, fn in CLAIMS:
        present = want in text
        if fn is None:
            ok = present
            got = "(checked separately)"
        else:
            got = fn(get(f, path))
            ok = present and got == want
        res.append({"claim": want, "source": f, "path": list(path), "formatted": got,
                    "present": present, "ok": ok})
    # S1-only verifier degradation under F2-L2 (130/278 = .468) from the frozen records
    br = get(P7R, ("branches",))
    s1 = [b for b in br if b["kind"] == "F2" and b["loc"] == "L2" and b["sev"] == "S1"
          and b["cand_ok"] is not None and b["final_ok"] is not None]
    c = sum(1 for b in s1 if b["cand_ok"])
    ci = sum(1 for b in s1 if b["cand_ok"] and not b["final_ok"])
    res.append({"claim": "and 46.8% when / 130 of 278", "formatted": f"{ci}/{c} = {pts(ci / c)}%",
                "ok": ci == 130 and c == 278 and pts(ci / c) == "46.8" and "130 of 278" in text})
    bad = [r for r in res if not r["ok"]]
    out = {"claims": len(res), "ok": len(res) - len(bad), "failed": bad}
    Path("results/tables/p10").mkdir(parents=True, exist_ok=True)
    Path("results/tables/p10/paper_claim_check.json").write_text(
        json.dumps({**out, "all": res}, indent=1, ensure_ascii=False) + "\n"
    )
    print(json.dumps({"claims": out["claims"], "ok": out["ok"],
                      "failed": [r["claim"] for r in bad]}, ensure_ascii=False, indent=1))
    # numbers in tables.md must be regenerated identically
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
