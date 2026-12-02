## 10. Verifier Reliability Analysis (exploratory)

These analyses use a disjoint split of 200 GSM8K and HotpotQA tasks: 100 development tasks for tuning, and 100 evaluation tasks scored once. They also include descriptive re-analyses of P7 data, labelled as such.

**Mechanisms.** On natural (non-injected) errors, the rewriting verifier:
- damaged 22.6% [17.3, 28.1] of correct candidates;
- repaired 15.4% [9.2, 22.7] of incorrect ones;
- revised 43.0% of correct candidates.

Its failures differ by domain:
- **GSM8K:** mainly correction failure and over-revision (miss rate .21; unnecessary revision .55).
- **HotpotQA:** mainly detection failure (miss rate .58).

**Alternative architectures** (evaluation split, Table 3; all arms on the same frozen executor candidates):

| Arm | Accuracy | Calls |
|---|---:|---:|
| No verifier | **.655** | 2 |
| Rewriting verifier | .540 | 3 |
| Selective revision (rewrite only when the probability-based score < τ, τ tuned on dev) | .620 | 3.24 |

- Detection-only (prompted confidence) and probability-based (first-token Yes/No) scores detected wrong candidates only weakly: AUROC .558 and .637.
- Both were over-confident: ECE .321 and .345.
- We distinguish prompted confidence from probability-based scoring, and claim no novelty for the latter (cf. LLM-as-a-Verifier).

## 11. Topology and Selective Recovery (exploratory)

**Topology** (Table 4; same model and prompts):

| Configuration | Accuracy | Calls |
|---|---:|---:|
| Single agent | .725 | 1 |
| Self-consistency over three samples | .750 | 3 |
| Planner + executor | .655 | 2 |
| Single + verifier | .595 | 2 |
| Planner + executor + verifier | .540 | 3 |
| Strong single prompt (plan, solve, check in one response) | .650 | 1 |

At matched calls, the three-role chain trailed self-consistency by 21.0 points [14.5, 28.5]. We do not generalize beyond this model and prompt family. The multi-role prompts were format-qualified, not accuracy-optimised.

**Selective recovery** (Table 5, Figure 9). After the chain returns, a controller chooses among KEEP, REVERIFY (+1 call), RETRY_EXECUTOR (+2), REPLAN (+3) and STOP. Every action was executed from every one of 400 states, so single-step policies are evaluated without importance weighting.
- **Always-act policies** damaged 19–23% of correct answers and had net gains with CIs including zero.
- **A logistic risk model** (trained on development states only) picked an action when predicted success exceeded KEEP's by a dev-tuned margin. It gained **+6.0 points [2.0, 10.0]** at budget 2, with 2.8% degradation, acting on about a quarter of states.
- **The oracle bound** was .775, so much of the loss is recoverable in principle.
- **Predicting damage was not possible** with our features: AUROC .43–.62 across actions and models. Predicting whether the current answer is wrong reached AUROC .76.
- **No recovery policy reached the .655 of simply omitting the verifier,** an option outside the controller's action set here.

## 12. Discussion

**Placebo controls.**
- In this system, meaning-preserving perturbations re-sampled about 13% of outcomes with no net direction. The placebo- and identity-referenced estimates therefore nearly coincide.
- The placebo arm is still informative. It shows how much churn any message change induces, so identity-replay noise (≈ 1.5%) must not be used as the noise floor for fault effects.
- Where perturbation sensitivity is asymmetric, for example a format that systematically helps or hurts, the two references would diverge. The placebo arm is the safeguard for that case.

**Where faults bite.**
- Corrupting the candidate on its way to the verifier was about twice as damaging as corrupting the plan. This is a descriptive contrast.
- Corruption of the candidate's reasoning also doubled the verifier's tendency to rewrite correct answers.
- Information loss was masked whenever the receiver could re-derive it from the task. Fault studies that withhold context therefore measure a different, more fragile system.

**Verification and recovery.**
- For this 7B model and prompt set, verification as implemented was net harmful.
- Selective recovery mostly helps by doing less.
- The binding problem for budgeted recovery is *predicting damage*, which our runtime signals could not do. This motivates the follow-up (`docs/rl_followup_design.md`): recovery decisions that include reverting the verifier, with explicit damage penalties and broader action coverage.

## 13. Limitations

- **Scope:** one model (Qwen2.5-7B-Instruct), one homogeneous three-role chain, and two short-answer domains. **Cross-model validation was blocked:** no alternative model was available without downloads.
- **Code:** HumanEval was excluded from the fault matrix because there was no independent semantic validator.
- **Fault types:** only F1 and F2 at two handoffs. F3–F5, other topologies and long-horizon tasks were not studied.
- **Measurement:** propagation evidence is text-based (coverage .97–.98) and can miss paraphrased propagation. HotpotQA scoring uses EM.
- **Preregistration:** local, git-committed and checksummed. **Not deposited** with an external registry.
- **Exploratory results** (Sections 10–11) involve many comparisons on 100 evaluation tasks, with single logged draws per action. They are hypothesis-generating.
- **Prompts:** the verifier prompt and the multi-role prompts were qualified for format rather than optimised. Verifier harm may be prompt-specific.

## 14. Conclusion

In a controlled, preregistered study of one multi-role LLM workflow:
- validated factual corruption of a handoff reliably lowered success beyond a meaning-preserving placebo, most at the executor→verifier boundary;
- information loss was masked by context redundancy;
- the verifier itself was a major failure channel;
- selective recovery under small call budgets helped only modestly, and only by avoiding harm.

Measuring perturbation noise with placebos rather than identity replay, and counting recovery-induced damage alongside repairs, are the methodological points we recommend for future multi-agent reliability studies.

## 15. Reproducibility Appendix

See `docs/p9_reproducibility.md`. In short:
- **Frozen confirmatory package:** `data/manifests/main_study_v1.json` with 37-file checksums.
- **Frozen analysis plan and code:** `configs/analysis/main_study_v1_analysis_plan.json` and `experiments/confirmatory.py`.
- **Result tables:** checksummed under `results/tables/p7` and `results/tables/p8`.
- **Figures and tables:** regenerated by `scripts/p9_figures.py`.
- **Paper numbers:** checked by `scripts/p9_verify_paper.py`.
- **Raw traces** (≈ 0.25 GB) are git-ignored and reproducible from the configs. Real-model execution needs a vLLM endpoint serving the pinned model revision.
