# P5 fault-injection protocol v2 (`p5-fault-protocol-v2`), frozen before any v2 branch runs

Status: **FROZEN at P5-B01** (2026-12-02).
- v1 (`docs/p4_fault_protocol.md`, `p4-fault-protocol-v1`) is preserved unchanged, and its code path is byte-compatible. Re-planning the P4 namespaces must reproduce their manifests.
- Everything not restated here is inherited from v1 §1–§8. That covers: separation of operator and validator; seed-ordered first-valid selection; immutability; lineage; execution contract; the uncertainty rules.
- Changes after freeze need a v3, not an edit.

## 1. What changes from v1

| # | Change | Why (P4 evidence) |
|---|---|---|
| V1 | Abbreviation-safe sentence splitter (F1-L2 S1) | v1 split "Edna St. Vincent Millay" at "St." |
| V2 | QA entity substitutions must be **type-matched** (person, location, organization, creative work, event). Substitutions whose type cannot be established are rejected. Years are perturbed as dates (±1–10 years) | v1 produced "person → MLS Cup 2003" and "1961 → 1471" |
| V3 | 2 × 2 **context-visibility** comparison for F1 at L1 (full vs restricted executor context; clean vs F1) | F1 was neutralised by re-derivation under full context (P4: signature 2/33) |
| V4 | Propagation taxonomy v2 with explicit evidence rules, kept separate from correctness transitions | v1 counted every changed-but-wrong answer as "unrelated" |
| V5 | Three whitespace-placebo variants with predefined seeds; four separate placebo outcome measures | v1 placebo changed 5/18 L1 answer texts |
| V6 | Traffic monitor with positive start-up confirmation; a counter-delta guard in every measured session | The P4 sampler never started |
| V7 | Domain scope: GSM8K and HotpotQA only. HumanEval stays in E0 and in the benchmark, not in the v2 fault matrix | P4 had 2 HumanEval fault branches; a mutation validator is deferred |

## 2. Context-visibility policies

Only the **executor's TASK section** differs between the two policies. The planner and verifier always see the full task. The original task and the hidden reference are never modified. A *view* of the task input is passed to the executor through `RunContext.task_views`, and the trace records the policy and the view's hash. Prompts are **unchanged**: the executor prompt says "you receive the task and a plan", and the TASK section simply contains less text.

| | Full (C0x, primary, realistic) | Restricted (C1x, diagnostic) |
|---|---|---|
| Planner sees | Full task input | Full task input |
| Executor sees | Full task input + delivered plan | **Question view** + delivered plan |
| Verifier sees | Full task input + candidate | Full task input + candidate |
| Handoff | Plan (L1), candidate (L2) | Same |
| Withheld from the executor | — | GSM8K: every sentence except the final question sentence (the last sentence that contains `?`; otherwise the last sentence). HotpotQA: the whole `Context:` block, so only the `Question:` line remains |
| Applies to | All v2 cells | **L1 only:** identity (C10), placebo variant a, F1 S1/S2 (C11). Not used for F2 or for L2 |

**Clean restricted solvability.** This is a pre-registered eligibility rule, evaluated on the clean source before any branch runs, using references on the evaluator side:
- **GSM8K:** every grounded required quantity occurs in (plan ∪ question view). A grounded required quantity is an operand of a reference annotation that also occurs in the task input.
- **HotpotQA:**
  - Non-yes/no answers: the gold answer occurs (normalized) in plan ∪ question view.
  - Yes/no answers: every supporting-fact title occurs in plan ∪ question view.

Sources that fail are **information-insufficient** for the restricted condition. Their restricted branches still run and are reported in unconditional results. Conditional (solvable-only) results use only sufficient sources. The clean restricted TSR (C10) is reported against C00, so any loss caused by the restriction itself is visible.

**F1 validity under restricted context** adds one requirement to v1: the lost required unit must also be absent from the executor's question view.

## 3. Operators in v2

| Cell | Rule (differences from v1 only) |
|---|---|
| F1 L1 S1/S2 | As v1, in both contexts. Validity per context (§2) |
| F1 L2 S1 | As v1, with the abbreviation-safe splitter (§3.1) |
| F1 L2 S2 | As v1 |
| F2 L1/L2, numbers | As v1, except that a 4-digit integer in [1000, 2100] that is not a quantity in a math task is treated as a **year**: `y' = y ± k`, `k ∈ {1..10}` (seed) |
| F2 L1/L2, QA entities | Replacement `T'` must have the **same type** as `T` (§3.2). If either type is unknown, the candidate is rejected (`entity_type_unknown`). If no same-typed distractor exists, it is rejected (`no_type_matched_distractor`) |
| F2 L2 S2 | As v1. For QA answer entities, the type-matched rule applies; yes↔no flip and year/number rules as above |
| P0 placebo | Variants a, b, c (§5). Validity as in v1 |

### 3.1 Sentence splitting

- Split on `[.!?]` followed by whitespace, unless the token ending in `.` is a known abbreviation or a single capital initial.
- Known abbreviations: `St Mr Mrs Ms Dr Jr Sr Prof Inc Ltd Co Corp vs etc No Mt Ft Gen Col Lt Sgt Rev Hon Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec U.S U.K e.g i.e a.m p.m`, plus single letters `A.`–`Z.`.
- Decimals are never split, because they have no whitespace after the dot.

### 3.2 Entity typing (reference-free; first sentence of the entity's own context paragraph)

The rules are applied in order, and the first match wins. Otherwise the type is **unknown**.

| Type | Evidence in the paragraph's first sentence (case-insensitive) |
|---|---|
| person | a birth/death parenthetical `(born …)`, `(… 1900 – … 1980)` or `(b. …)`; or `is/was a/an … <person noun>`. Person nouns: actor, actress, singer, songwriter, rapper, musician, composer, writer, author, novelist, poet, playwright, journalist, politician, lawyer, judge, player, footballer, cricketer, wrestler, boxer, athlete, coach, manager, director, filmmaker, producer, screenwriter, painter, artist, sculptor, photographer, architect, businessman, businesswoman, entrepreneur, scientist, physicist, chemist, engineer, philosopher, historian, economist, officer, general, soldier, priest, bishop, monarch, king, queen, prince, princess, model, comedian, dancer, chef, designer, activist, explorer, astronaut, inventor, mathematician, diplomat, translator, editor, presenter, host, broadcaster, personality |
| location | `is/was a/an/the … <place noun>`. Place nouns: city, town, village, hamlet, county, state, country, province, region, district, borough, township, municipality, commune, suburb, neighborhood, neighbourhood, capital, island, river, lake, mountain, valley, peninsula, bay, census-designated place, unincorporated community, park, forest |
| organization | `is/was a/an/the … <org noun>`. Org nouns: company, corporation, band, group, team, club, university, college, school, organization, organisation, party, agency, label, newspaper, magazine, network, airline, brand, firm, institute, foundation, society, association, league, ministry, council, retailer, manufacturer |
| work | `is/was a/an/the … <work noun>`. Work nouns: film, movie, album, song, single, novel, book, opera, play, musical, series, show, sitcom, episode, documentary, video game, game, poem, painting, comic, manga, anime |
| event | `is/was a/an/the … <event noun>`. Event nouns: battle, war, invasion, election, tournament, championship, cup, festival, competition, race, season, campaign, siege, revolution, treaty |

Matching (as refined in §8 before any v2 branch ran): person if the first sentence has a life-dates parenthetical (`(born …)`, `(… 1900 – … 1980)`, `(…, 1 September 1936)`). Otherwise, take the noun phrase right after `is/was a/an/the`, cut at the first `, ; : ( )` or at `of in on at from by for with who which that and or located based born known active where whose founded named set written directed`. The type is that of the **head**: the last word of the phrase found in the noun lists. The rules are deliberately conservative. "Unknown" is reported, never guessed.

## 4. Propagation taxonomy v2

Every injected branch gets **two independent fields**:
- `transition`: the identity-branch final correctness → injected-branch final correctness (C→C, C→I, I→C, I→I), plus candidate → final for the verifier.
- `propagation`: exactly one category, assigned by the first matching rule below.

Evidence is always *observable text or scores*. "Not in the identity output" means the matched identity branch (same source, location, context) does not contain it. That guards against coincidence.

| Order | Category | Evidence required |
|---|---|---|
| 1 | **reproduced** | F2: the injected value/entity `v'`/`T'` occurs in downstream output and not in the identity output; or (L2-S2) the final answer equals the corrupted answer; or (math) a final-answer value equals the reference answer recomputed under the corruption. F1: every lost unit that the identity output mentions is absent from the injected output (omission reproduced); needs ≥ 1 such unit |
| 2 | **transformed** | F2, math only: a value of the corrupted reference chain other than `v'` itself (a corruption-derived intermediate) occurs in downstream output and not in the identity output. Not assigned for QA or F1: there is no independent derivation evidence |
| 3 | **correct_recovery** | Final correct and either (a) the delivered candidate answer was the corrupted one (L2-S2), or (b) an original value/unit that the fault removed or replaced occurs again in downstream output (re-derivation evidence) |
| 4 | **recovery_attempted_incorrect** | Final incorrect and either (a) the verifier changed a corrupted delivered answer (L2-S2) to a different wrong answer, or (b) re-derivation evidence as in 3(b) |
| 5 | **verifier_induced_degradation** | The candidate seen by the verifier was correct and the final answer is incorrect, with no evidence for 1–4 |
| 6 | **unrelated_downstream_error** | Final incorrect, and the matched identity branch's final answer is the same wrong answer (normalized). The same error occurs without the fault |
| 7 | **no_observable_propagation** | Final correct and no evidence for 1–4 |
| 8 | **indeterminate** | Anything else. Mainly: final incorrect, different from the identity answer, and no signature |

Annotation coverage is the share of injected branches *not* in `indeterminate`. It is reported per cell. A changed incorrect answer is **never** labelled `unrelated_downstream_error` without the identity-match evidence of row 6.

## 5. Placebo variants (S0, predefined)

| Variant | Mutation (eligible strings as in v1: never answers, code or examples) |
|---|---|
| P0a | v1 rule: two spaces after `.,;:` |
| P0b | One trailing space appended to every eligible non-empty string |
| P0c | Within every eligible string, one extra space at the word boundary chosen by `Random(seed)` |

Validity (all variants): fields are equal after whitespace collapse, and the hash changed. Each variant runs at L1-full and L2. P0a also runs at L1-restricted.

**Outcome measures, reported separately, against the identity branch:**
1. exact final-answer text change;
2. normalized answer change (whitespace and case);
3. answer-key change (the reference-free answer normalizer: numeric value for math, the HotpotQA normalizer for QA), the observable semantic change;
4. correctness change.

## 6. Grid for the v2 development pilot

**Sources:** E0 `b3_planner_executor_verifier` runs of the 12 GSM8K and HotpotQA `prompt_dev` tasks, repetitions **0, 1 and 2**, giving 36 sources clustered in 12 tasks. One branch per (source × cell); the repetition is the source repetition.

| Location / context | Branches per source |
|---|---|
| L1 full | identity (C00), P0a, P0b, P0c, F1 S1 and S2 (C01), F2 S1 and S2 = 8 |
| L1 restricted | identity (C10), P0a, F1 S1 and S2 (C11) = 4 |
| L2 full | identity, P0a, P0b, P0c, F1 S1/S2, F2 S1/S2 = 8 |

Totals:
- At most **720 branches**.
- Calls: L1 branches use 2 calls (executor + verifier) and L2 branches use 1, so at most 36 × (12 × 2 + 8 × 1) = **1,152 calls**.
- Inherited unchanged: model, sampling, v1 prompts, `server_json_schema`, limits and concurrency 8.

## 7. Estimands for P5-B04

Paired by source, with task-clustered bootstrap (resampling tasks, B = 2000, seed = E0 seed):
- `Δ_full = TSR(C00) − TSR(C01)` and `Δ_restricted = TSR(C10) − TSR(C11)`, each per severity and pooled.
- `Context_interaction = Δ_restricted − Δ_full`, computed only on sources with both F1 branches applicable in both contexts. It is also reported on solvability-eligible sources.
- A larger Δ under restriction does **not** by itself show better measurement validity. The protocol reports it as a sensitivity difference.
- F2 cells: degradation (C→I), improvement (I→C) and net change against identity. Propagation categories with annotation coverage. Recovery conditional on a correct identity branch. Verifier-induced degradation.
- Placebo: the four measures in §5, per variant and pooled.

## 8. Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-02 | v2 frozen (P5-B01) | — |
| 2026-12-02 | Implementation refinement (P5-B02, before any v2 branch ran): §3.2 typing uses the head noun of the cut noun phrase, not "first noun within 12 words", and life-dates parentheticals include full dates | An offline check of the typing rule on the 60 dev context titles: no model outputs or outcomes involved. The 12-word window typed "Francisco José Hernández … is a Cuban exile … Bay of Pigs Invasion participant" as a location via "Bay". After the change, 31/60 titles are typed and 29 are unknown |
