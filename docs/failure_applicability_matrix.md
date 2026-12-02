# Failure Injection Applicability Matrix (P2.8, updated P4-B02)

## P4 runtime matrix (frozen 2026-12-01; binding)

Domain × operator × location, as implemented in P4. Legend: **A** = run when applicable at runtime; **A\*** = only if the plan restates a docstring example; **N** = excluded, never forced.

| | F1 L1 (plan) | F1 L2 (candidate) | F2 L1 (plan) | F2 L2 (candidate) | P0 placebo L1 / L2 | Identity L1 / L2 |
|---|---|---|---|---|---|---|
| GSM8K | A: required quantity removed (reference annotations) | A: required value withheld | A: reference recompute changes the answer | A: S1 recompute; S2 answer scored wrong | A / A | A / A |
| HotpotQA | A: gold title or answer removed | A: gold unit withheld | A: gold title → distractor title, or answer number | A: S1 gold unit; S2 answer scored wrong | A / A | A / A |
| HumanEval | **N** (no required-constraint validator) | **N** (derivation not scored) | **A\*** (sandbox: canonical output ≠ corrupted literal) | **N** (needs mutation testing) | A (non-code strings) / A (reasoning only) | A / A |

Runtime applicability and validity rates come from the P4-B05 pilot (`docs/p4_pilot_results.md`). The P2.8 desk analysis below is kept unchanged for the record.


**Scope.** This is a desk investigation from dataset structure. No LLM was run.

Injection targets are **inter-agent messages** (planner→executor, L1; executor→verifier, L2), not task inputs. Whether an operator applies to a particular run depends on what the planner or executor actually wrote, so the *runtime* applicability rate can only be measured in P4/P5. What the data shows now is whether the task provides a checkable target that a message is *likely* to contain, and whether the hidden reference can validate a corruption **semantically**.

## Structural measurements (120 sampled tasks per dataset = pilot + main candidate)

| Measure | GSM8K | HumanEval | HotpotQA |
|---|---|---|---|
| Checkable units in task | distinct numbers in question: median 3 (IQR 2–4); 2/120 have none (number words) | docstring examples (`>>>`/"example"): median 1 (IQR 1–2); 11/120 have none | gold supporting facts: median 2 (range 2–8) |
| Units the reference depends on | question numbers reused in reference rationale: ≥1 in 118/120, ≥2 in 106/120 | hidden test asserts: median 7 (IQR 5–10) | supporting-fact titles and sentence IDs; 94 bridge / 26 comparison |
| Independent re-derivation risk | high: the executor sees the full question | high: the executor sees the prompt | high: the answer string occurs in the supplied context for 116/120 |

## Domain × failure matrix

Legend: **A** = applicable with semantic validation from hidden references; **P** = applicable, but validation is partial (needs extra rules or audit); **N** = not meaningful / not representable; **M** = only measurable at runtime.

| Capability | GSM8K | HumanEval | HotpotQA |
|---|---|---|---|
| **F1 Information loss** (drop a plan fact) | **A**: the dropped fact contains a question number used in the rationale | **P**: dropped constraint/example; "required" only if hidden tests exercise it, which needs a per-constraint probe | **A**: the dropped fact mentions a gold supporting-fact entity or title |
| **F2 Factual corruption** (replace a value) | **A**: replace number v→v′; validate by recomputing the reference path with v′ (answer must change) | **P**: changed example output or boundary value; validate by running the hidden tests against a canonical solution adapted to the corrupted spec, which is hard in general → restrict to *example-value* corruption checked against canonical outputs | **A**: replace a bridge entity with another title from the supplied context; validate against the supporting facts |
| **F3 Instruction conflict** | **P**: add an incompatible constraint ("answer must be negative"); detectable against the question | **P**: conflicting signature or return-type requirement; detectable against the prompt | **P**: "answer with a date" for a person question; detectable against the question type |
| **F4 Tool failure** | **N** in the current chain (no tools); possible with a calculator tool | **A** if a self-test tool is added (controlled error output); delivery format is a confound (Woo et al. 2026) | **N** (no retrieval tool, by design) |
| **F5 Premature termination** | **A** (control flow; domain-independent) | **A** | **A** |
| Placebo (format / paraphrase) | **A** | **A** (paraphrase must not alter identifiers or literals) | **A** |
| Observable intermediate signature | **A**: v′ or a v′-derived quantity in executor `intermediate` / `reasoning` | **P**: the code implements the corrupted constraint; detect by running a fault-specific probe test in the sandbox | **A**: the substituted entity appears in reasoning or answer |
| Independent verification (no ground truth) | **A**: the verifier can recompute from the question | **P**: the verifier can reason about the code; executing it would need a verifier-side sandbox tool (design choice) | **A**: the verifier can check against the context |
| Targeted recovery | **A**: regenerate the executor with a corrected or re-derived plan | **A**: regenerate code; the verifier can request revision | **A**: re-plan or re-execute with the context |
| Runtime applicability rate | **M** | **M** | **M** |

## Implications for P4 and direction C
1. **GSM8K and HotpotQA support the core F1/F2 operators with clean semantic validation.** They should carry the primary fault conditions.
2. **HumanEval is the weak point for semantic validity.** Recommendation: restrict HumanEval F2 to docstring-example value corruption, validated by evaluating the canonical solution on the example input. Restrict F1 to dropping examples or constraints that a hidden-test probe shows matter. Report HumanEval fault results separately, and cover HumanEval mainly through the recovery and budget experiments (E5/E6) and F5.
3. **Re-derivation is the main threat to effect size.** All three domains give the executor the original task, so injected plan errors can be bypassed. This is realistic, and it is exactly where the measured noise floor and CRR matter. But if pilot effects are near zero, the registered lever is the **restricted-context variant** (plan §8.3), in which the executor receives the plan and not the full task. Decide this from pilot data only and record it.
4. **Applicability is decided at runtime.** The P4 engine must record `applicable = false` and must not substitute a different target. Applicability rates per domain are a P5 deliverable.
