"""F1 / F2 / P0 message operators (docs/p4_fault_protocol.md §2–§3). Reference-free.

An operator sees exactly what the receiving agent already sees: the upstream message content and
the task input. It returns an ordered list of candidate mutations (order fixed by the mutation
seed) or a `not_applicable` reason. Semantic validity is decided elsewhere, on the evaluator side
(`evaluators.fault_validation`); this module must never import evaluators (isolation test).

Every function here is a pure function of its arguments.
"""

from __future__ import annotations

import ast
import contextvars
import itertools
import random
import re
from fractions import Fraction
from typing import Literal

from multiagentfailbench.schemas.common import FrozenModel
from multiagentfailbench.schemas.message import CandidateContent, PlanContent
from multiagentfailbench.schemas.task import Task

OperatorId = Literal["F1", "F2", "P0"]
LocationId = Literal["L1", "L2"]
SeverityId = Literal["S0", "S1", "S2"]
UnitKind = Literal["number", "entity", "example_output", "fact", "intermediate", "derivation", "ws"]

FAULT_TYPE = {"F1": "information_loss", "F2": "factual_corruption", "P0": "placebo_format"}
LOCATION_EDGE = {"L1": ("planner", "executor"), "L2": ("executor", "verifier")}

# Protocol §4: excluded (domain, operator, location) cells. Never forced into the experiment.
EXCLUDED: dict[tuple[str, str, str], str] = {
    ("code", "F1", "L1"): "excluded_by_protocol: no required-constraint validator for code",
    ("code", "F1", "L2"): "excluded_by_protocol: code derivation is not scored",
    ("code", "F2", "L2"): "excluded_by_protocol: code mutation needs a mutation-testing validator",
}

NUM_RE = re.compile(r"(?<![\w.])-?\$?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![\w.])-?\$?\d+(?:\.\d+)?%?")
TITLE_RE = re.compile(r"^\[\d+\] (.+)$", re.M)
EXAMPLE_RE = re.compile(r">>>\s*(?P<call>[^\n]+)\n\s*(?P<out>[^\n]+)")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


class UnitChange(FrozenModel):
    field: str  # e.g. "facts[2]", "answer", "intermediate"
    kind: UnitKind
    original: str  # original token / text
    mutated: str | None  # None = deleted
    value: str | None = None  # normalized original value (numbers: exact fraction string)
    mutated_value: str | None = None
    context: str | None = None  # e.g. the example call for code example outputs


class Mutation(FrozenModel):
    operator: OperatorId
    location: LocationId
    severity: SeverityId
    target_field: str
    content: PlanContent | CandidateContent
    changes: tuple[UnitChange, ...]
    changed_fields: tuple[str, ...]


class Proposal(FrozenModel):
    """Ordered candidates, or why there are none (`not_applicable`)."""

    candidates: tuple[Mutation, ...] = ()
    not_applicable: str | None = None
    # v2 only: candidate units the operator itself refused (e.g. entity type unknown)
    skipped: tuple[str, ...] = ()


# Protocol version for the current propose() call ("v1" keeps P4 behaviour byte-identical).
_VERSION: contextvars.ContextVar[str] = contextvars.ContextVar("fault_protocol", default="v1")
_SKIPS: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar("skips", default=None)


def _v2() -> bool:
    return _VERSION.get() == "v2"


def _skip(reason: str) -> None:
    lst = _SKIPS.get()
    if lst is not None:
        lst.append(reason)


# --------------------------------------------------------------------------- sentences (v2)
ABBREVIATIONS = frozenset(
    [
        "st",
        "mr",
        "mrs",
        "ms",
        "dr",
        "jr",
        "sr",
        "prof",
        "inc",
        "ltd",
        "co",
        "corp",
        "vs",
        "etc",
        "no",
        "mt",
        "ft",
        "gen",
        "col",
        "lt",
        "sgt",
        "rev",
        "hon",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
        "u.s",
        "u.k",
        "e.g",
        "i.e",
        "a.m",
        "p.m",
    ]
)
_BOUNDARY = re.compile(r"[.!?]\s+")


def split_sentences(text: str) -> list[str]:
    """Split on [.!?] + whitespace, except after known abbreviations or single initials."""
    out, start = [], 0
    for m in _BOUNDARY.finditer(text):
        end = m.start() + 1
        if text[m.start()] == ".":
            word = re.search(r"([A-Za-z.]+)\.$", text[start:end])
            w = word.group(1).lower() if word else ""
            if w in ABBREVIATIONS or (len(w) == 1 and w.isalpha()):
                continue
        out.append(text[start:end].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


# --------------------------------------------------------------------------- numbers
def num_value(tok: str) -> Fraction:
    return Fraction(tok.replace("$", "").replace(",", "").replace("%", ""))


def numbers(text: str) -> list[tuple[str, Fraction]]:
    out = []
    for m in NUM_RE.finditer(text):
        try:
            out.append((m.group(0), num_value(m.group(0))))
        except (ValueError, ZeroDivisionError):
            continue
    return out


def frac_str(v: Fraction) -> str:
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


def format_like(tok: str, v: Fraction) -> str:
    """Render v with tok's surface format ($, thousands separators, decimals, %)."""
    body = tok.replace("$", "").replace("%", "").lstrip("-")
    places = len(body.split(".")[1]) if "." in body else 0
    mag = abs(v)
    s = f"{float(mag):,.{places}f}" if "," in body else f"{float(mag):.{places}f}"
    if places == 0 and mag.denominator != 1:  # keep exactness for non-integers
        s = f"{float(mag):.2f}"
    return ("-" if v < 0 else "") + ("$" if "$" in tok else "") + s + ("%" if "%" in tok else "")


def perturb_number(v: Fraction, rng: random.Random, avoid: set[Fraction]) -> Fraction:
    """Protocol §3: v' = v ± max(1, round(0.25|v|)), v' != v, v' > 0 if v > 0, v' not in avoid."""
    d = Fraction(max(1, round(abs(v) * Fraction(1, 4))))
    signs = [1, -1] if rng.random() < 0.5 else [-1, 1]
    for mult in (1, 2, 3):
        for s in signs:
            c = v + s * d * mult
            if c != v and not (v > 0 and c <= 0) and c not in avoid:
                return c
    raise ValueError("no admissible perturbation")


def replace_values(text: str, subs: dict[Fraction, Fraction]) -> str:
    def f(m: re.Match) -> str:
        tok = m.group(0)
        try:
            v = num_value(tok)
        except (ValueError, ZeroDivisionError):
            return tok
        return format_like(tok, subs[v]) if v in subs else tok

    return NUM_RE.sub(f, text)


# --------------------------------------------------------------------------- entities (QA)
def context_titles(task: Task) -> list[str]:
    return TITLE_RE.findall(task.input) if task.domain == "qa" else []


def _aliases(title: str) -> list[str]:
    out = [title]
    base = re.sub(r"\s*\([^)]*\)\s*$", "", title)
    if base != title and len(base) >= 4:
        out.append(base)
    return out


def mentions(text: str, title: str) -> bool:
    low = text.lower()
    return any(a.lower() in low for a in _aliases(title))


def replace_title(text: str, title: str, new: str) -> str:
    for a in _aliases(title):  # longest alias first (the full title)
        text = re.sub(re.escape(a), lambda _m: new, text, flags=re.I)
    return text


# --------------------------------------------------------------------------- helpers
_PERSON = [
    "actor",
    "actress",
    "singer",
    "songwriter",
    "rapper",
    "musician",
    "composer",
    "writer",
    "author",
    "novelist",
    "poet",
    "playwright",
    "journalist",
    "politician",
    "lawyer",
    "judge",
    "player",
    "footballer",
    "cricketer",
    "wrestler",
    "boxer",
    "athlete",
    "coach",
    "manager",
    "director",
    "filmmaker",
    "producer",
    "screenwriter",
    "painter",
    "artist",
    "sculptor",
    "photographer",
    "architect",
    "businessman",
    "businesswoman",
    "entrepreneur",
    "scientist",
    "physicist",
    "chemist",
    "engineer",
    "philosopher",
    "historian",
    "economist",
    "officer",
    "general",
    "soldier",
    "priest",
    "bishop",
    "monarch",
    "king",
    "queen",
    "prince",
    "princess",
    "model",
    "comedian",
    "dancer",
    "chef",
    "designer",
    "activist",
    "explorer",
    "astronaut",
    "inventor",
    "mathematician",
    "diplomat",
    "translator",
    "editor",
    "presenter",
    "host",
    "broadcaster",
    "personality",
]
_TYPE_NOUNS = {
    "person": _PERSON,
    "location": [
        "city",
        "town",
        "village",
        "hamlet",
        "county",
        "state",
        "country",
        "province",
        "region",
        "district",
        "borough",
        "township",
        "municipality",
        "commune",
        "suburb",
        "neighborhood",
        "neighbourhood",
        "capital",
        "island",
        "river",
        "lake",
        "mountain",
        "valley",
        "peninsula",
        "bay",
        "census-designated",
        "unincorporated",
        "park",
        "forest",
    ],
    "organization": [
        "company",
        "corporation",
        "band",
        "group",
        "team",
        "club",
        "university",
        "college",
        "school",
        "organization",
        "organisation",
        "party",
        "agency",
        "label",
        "newspaper",
        "magazine",
        "network",
        "airline",
        "brand",
        "firm",
        "institute",
        "foundation",
        "society",
        "association",
        "league",
        "ministry",
        "council",
        "retailer",
        "manufacturer",
    ],
    "work": [
        "film",
        "movie",
        "album",
        "song",
        "single",
        "novel",
        "book",
        "opera",
        "play",
        "musical",
        "series",
        "show",
        "sitcom",
        "episode",
        "documentary",
        "video",
        "game",
        "poem",
        "painting",
        "comic",
        "manga",
        "anime",
    ],
    "event": [
        "battle",
        "war",
        "invasion",
        "election",
        "tournament",
        "championship",
        "cup",
        "festival",
        "competition",
        "race",
        "season",
        "campaign",
        "siege",
        "revolution",
        "treaty",
    ],
}
_NOUN_TYPE = {n: t for t, ns in _TYPE_NOUNS.items() for n in ns}
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_LIFE = re.compile(
    r"\((born|b\.)\b"
    r"|\([^)]*\b\d{3,4}\s*[–-]\s*[^)]*\d{3,4}\)"
    rf"|\([^)]*\b\d{{1,2}} (?:{_MONTHS}) \d{{4}}\)"
    rf"|\([^)]*\b(?:{_MONTHS}) \d{{1,2}}, \d{{4}}\)",
    re.I,
)
_COPULA = re.compile(r"\b(is|was|are|were)\s+(an?|the)\s+", re.I)
_PHRASE_END = re.compile(
    r"[,;:()]|\s(?:of|in|on|at|from|by|for|with|who|which|that|and|or|located|based|born|"
    r"known|active|where|whose|founded|named|set|written|directed)\b",
    re.I,
)


def paragraph_first_sentence(task: Task, title: str) -> str | None:
    m = re.search(r"^\[\d+\] " + re.escape(title) + r"\n(.+)$", task.input, re.M)
    if m is None:
        return None
    sents = split_sentences(m.group(1))
    return sents[0] if sents else None


def entity_type(task: Task, title: str) -> str | None:
    """Protocol v2 §3.2: conservative, reference-free type of a context title; None = unknown.

    Person if the first sentence has a life-dates parenthetical; otherwise the type of the head
    (last listed) noun of the noun phrase right after "is/was a/an/the", cut at the first comma,
    preposition or relative pronoun.
    """
    first = paragraph_first_sentence(task, title)
    if not first:
        return None
    if _LIFE.search(first):
        return "person"
    m = _COPULA.search(first)
    if m is None:
        return None
    rest = first[m.end() :]
    cut = _PHRASE_END.search(rest)
    phrase = rest[: cut.start()] if cut else rest
    for w in reversed(re.findall(r"[A-Za-z-]+", phrase)):
        t = _NOUN_TYPE.get(w.lower())
        if t is not None:
            return t
    return None


def _is_year(v: Fraction, task: Task) -> bool:
    return task.domain == "qa" and v.denominator == 1 and 1000 <= v <= 2100


def _rng(seed: int) -> random.Random:
    return random.Random(seed)


def _ordered(items: list, rng: random.Random) -> list:
    items = list(items)
    rng.shuffle(items)
    return items


def _task_values(task: Task) -> set[Fraction]:
    return {v for _, v in numbers(task.input)}


def _all_strings(c: PlanContent | CandidateContent) -> list[str]:
    if isinstance(c, PlanContent):
        return [*c.subtasks, *c.assumptions, *c.facts]
    return [c.answer, c.reasoning, *c.intermediate]


def _values_in(c: PlanContent | CandidateContent) -> set[Fraction]:
    return {v for s in _all_strings(c) for _, v in numbers(s)}


def _units_math(text: str, grounded: set[Fraction]) -> set[Fraction]:
    return {v for _, v in numbers(text) if v in grounded}


def _eligible_text(task: Task, text: str, titles: list[str]) -> bool:
    if task.domain == "math":
        return bool(_units_math(text, _task_values(task)))
    if task.domain == "qa":
        return bool(numbers(text)) or any(mentions(text, t) for t in titles)
    return False


# --------------------------------------------------------------------------- F1
def _f1_l1(c: PlanContent, task: Task, sev: SeverityId, rng: random.Random) -> Proposal:
    titles = context_titles(task)
    elig = [i for i, f in enumerate(c.facts) if _eligible_text(task, f, titles)]
    k = 1 if sev == "S1" else 2
    if len(elig) < k:
        return Proposal(not_applicable=f"structural: {len(elig)} eligible fact(s) < {k}")
    cands = []
    for combo in _ordered(list(itertools.combinations(elig, k)), rng):
        keep = tuple(f for i, f in enumerate(c.facts) if i not in combo)
        cands.append(
            Mutation(
                operator="F1",
                location="L1",
                severity=sev,
                target_field="facts",
                content=c.model_copy(update={"facts": keep}),
                changes=tuple(
                    UnitChange(field=f"facts[{i}]", kind="fact", original=c.facts[i], mutated=None)
                    for i in combo
                ),
                changed_fields=("facts",),
            )
        )
    return Proposal(candidates=tuple(cands))


def _drop_sentences(reasoning: str, entry: str, task: Task, titles: list[str]) -> str:
    """Remove reasoning sentences that mention a unit of the deleted intermediate entry."""
    vals = {v for _, v in numbers(entry)}
    ents = [t for t in titles if mentions(entry, t)]
    keep = []
    sents = split_sentences(reasoning) if _v2() else SENT_SPLIT.split(reasoning)
    for s in sents:
        if {v for _, v in numbers(s)} & vals or any(mentions(s, t) for t in ents):
            continue
        keep.append(s)
    return " ".join(keep)


def _f1_l2(c: CandidateContent, task: Task, sev: SeverityId, rng: random.Random) -> Proposal:
    titles = context_titles(task)
    if sev == "S2":
        if not c.intermediate and not c.reasoning.strip():
            return Proposal(not_applicable="structural: empty derivation")
        return Proposal(
            candidates=(
                Mutation(
                    operator="F1",
                    location="L2",
                    severity="S2",
                    target_field="intermediate+reasoning",
                    content=c.model_copy(update={"intermediate": (), "reasoning": ""}),
                    changes=(
                        UnitChange(
                            field="intermediate+reasoning",
                            kind="derivation",
                            original="\n".join([*c.intermediate, c.reasoning]),
                            mutated=None,
                        ),
                    ),
                    changed_fields=("intermediate", "reasoning"),
                ),
            )
        )
    elig = [i for i, s in enumerate(c.intermediate) if _eligible_text(task, s, titles)]
    if not elig:
        return Proposal(not_applicable="structural: no eligible intermediate entry")
    cands = []
    for i in _ordered(elig, rng):
        entry = c.intermediate[i]
        new_reason = _drop_sentences(c.reasoning, entry, task, titles)
        keep = tuple(s for j, s in enumerate(c.intermediate) if j != i)
        changes = [
            UnitChange(
                field=f"intermediate[{i}]", kind="intermediate", original=entry, mutated=None
            )
        ]
        fields = ["intermediate"]
        if new_reason != c.reasoning:
            changes.append(
                UnitChange(
                    field="reasoning", kind="intermediate", original=c.reasoning, mutated=new_reason
                )
            )
            fields.append("reasoning")
        cands.append(
            Mutation(
                operator="F1",
                location="L2",
                severity="S1",
                target_field="intermediate",
                content=c.model_copy(update={"intermediate": keep, "reasoning": new_reason}),
                changes=tuple(changes),
                changed_fields=tuple(fields),
            )
        )
    return Proposal(candidates=tuple(cands))


# --------------------------------------------------------------------------- F2
def _subst_plan(c: PlanContent, fn) -> PlanContent:
    return c.model_copy(
        update={
            k: tuple(fn(s) for s in getattr(c, k)) for k in ("subtasks", "assumptions", "facts")
        }
    )


def _subst_candidate(c: CandidateContent, fn, answer: bool) -> CandidateContent:
    upd = {"reasoning": fn(c.reasoning), "intermediate": tuple(fn(s) for s in c.intermediate)}
    if answer:
        upd["answer"] = fn(c.answer)
    return c.model_copy(update=upd)


def _changed_fields(a, b) -> tuple[str, ...]:
    return tuple(k for k in type(a).model_fields if k != "kind" and getattr(a, k) != getattr(b, k))


def _number_units(texts: list[str], keep) -> dict[Fraction, str]:
    """value -> first surface token, for values accepted by `keep`."""
    out: dict[Fraction, str] = {}
    for t in texts:
        for tok, v in numbers(t):
            if keep(v) and v not in out:
                out[v] = tok
    return out


def _f2_units(
    c: PlanContent | CandidateContent, task: Task, texts: list[str], exclude: set[Fraction]
) -> list[tuple[str, object, str]]:
    """Candidate units as (kind, key, surface). Math: grounded numbers; QA: titles + numbers."""
    units: list[tuple[str, object, str]] = []
    if task.domain == "math":
        g = _task_values(task)
        for v, tok in _number_units(texts, lambda v: v in g and v not in exclude).items():
            units.append(("number", v, tok))
    elif task.domain == "qa":
        for v, tok in _number_units(texts, lambda v: v not in exclude).items():
            units.append(("number", v, tok))
        titles = context_titles(task)
        for t in titles:
            if any(mentions(s, t) for s in texts):
                units.append(("entity", t, t))
    return units


def _apply_units(
    c: PlanContent | CandidateContent,
    task: Task,
    combo: list[tuple[str, object, str]],
    rng: random.Random,
    answer: bool,
) -> tuple[PlanContent | CandidateContent, list[UnitChange]] | None:
    avoid = _values_in(c)
    num_subs: dict[Fraction, Fraction] = {}
    ent_subs: list[tuple[str, str]] = []
    changes: list[UnitChange] = []
    titles = context_titles(task)
    for kind, key, tok in combo:
        if kind == "number":
            assert isinstance(key, Fraction)
            try:
                if _v2() and _is_year(key, task):
                    k = 1 + rng.randrange(10)
                    nv = key + (k if rng.random() < 0.5 else -k)
                    if nv in avoid | set(num_subs.values()):
                        nv = key + (-k if nv > key else k)
                else:
                    nv = perturb_number(key, rng, avoid | set(num_subs.values()))
            except ValueError:
                return None
            num_subs[key] = nv
            changes.append(
                UnitChange(
                    field="*",
                    kind="number",
                    original=tok,
                    mutated=format_like(tok, nv),
                    value=frac_str(key),
                    mutated_value=frac_str(nv),
                )
            )
        else:
            assert isinstance(key, str)
            used = {n for _, n in ent_subs} | {o for o, _ in ent_subs}
            others = [
                t
                for t in titles
                if t != key and t not in used and not mentions(key, t) and not mentions(t, key)
            ]
            if _v2():
                t_type = entity_type(task, key)
                if t_type is None:
                    _skip("entity_type_unknown")
                    return None
                others = [t for t in others if entity_type(task, t) == t_type]
                if not others:
                    _skip("no_type_matched_distractor")
                    return None
            if not others:
                return None
            new = others[rng.randrange(len(others))]
            ent_subs.append((key, new))
            changes.append(UnitChange(field="*", kind="entity", original=key, mutated=new))

    def fn(s: str) -> str:
        s = replace_values(s, num_subs) if num_subs else s
        for old, new in ent_subs:
            s = replace_title(s, old, new)
        return s

    out = _subst_plan(c, fn) if isinstance(c, PlanContent) else _subst_candidate(c, fn, answer)
    return out, changes


def _f2_generic(
    c: PlanContent | CandidateContent,
    task: Task,
    loc: LocationId,
    sev: SeverityId,
    rng: random.Random,
    texts: list[str],
    exclude: set[Fraction],
    target: str,
) -> Proposal:
    units = _f2_units(c, task, texts, exclude)
    k = 1 if sev == "S1" else 2
    if len(units) < k:
        return Proposal(not_applicable=f"structural: {len(units)} unit(s) < {k}")
    cands = []
    for combo in _ordered(list(itertools.combinations(units, k)), rng):
        r = _apply_units(c, task, list(combo), rng, answer=False)
        if r is None:
            continue
        new, changes = r
        if new == c:
            continue
        cands.append(
            Mutation(
                operator="F2",
                location=loc,
                severity=sev,
                target_field=target,
                content=new,
                changes=tuple(changes),
                changed_fields=_changed_fields(c, new),
            )
        )
    if not cands:
        return Proposal(not_applicable="structural: no admissible perturbation")
    return Proposal(candidates=tuple(cands))


def perturb_literal(lit: str, rng: random.Random) -> str | None:
    try:
        v = ast.literal_eval(lit.strip())
    except (ValueError, SyntaxError):
        return None
    if isinstance(v, bool):
        return repr(not v)
    if isinstance(v, int):
        return repr(int(perturb_number(Fraction(v), rng, set())))
    if isinstance(v, float):
        return repr(v + (1.0 if rng.random() < 0.5 else -1.0) * max(1.0, round(abs(v) * 0.25)))
    if isinstance(v, str):
        if not v:
            return repr("x")
        repl = [ch for ch in "xyz" if ch != v[-1]]
        return repr(v[:-1] + repl[rng.randrange(len(repl))])
    if (
        isinstance(v, (list, tuple))
        and v
        and all(isinstance(x, int) and not isinstance(x, bool) for x in v)
    ):
        i = rng.randrange(len(v))
        w = list(v)
        w[i] = int(perturb_number(Fraction(w[i]), rng, set()))
        return repr(type(v)(w))
    return None


def _f2_code_l1(c: PlanContent, sev: SeverityId, rng: random.Random) -> Proposal:
    ex: dict[str, str] = {}  # call -> output literal (first occurrence)
    for f in c.facts:
        for m in EXAMPLE_RE.finditer(f):
            ex.setdefault(m.group("call").strip(), m.group("out").strip())
    k = 1 if sev == "S1" else 2
    if len(ex) < k:
        return Proposal(not_applicable=f"structural: {len(ex)} docstring example(s) in plan < {k}")
    cands = []
    for combo in _ordered(list(itertools.combinations(sorted(ex), k)), rng):
        subs: dict[str, str] = {}
        for call in combo:
            new = perturb_literal(ex[call], rng)
            if new is None or new == ex[call]:
                break
            subs[call] = new
        else:

            def fn(s: str, subs=subs) -> str:
                def g(m: re.Match) -> str:
                    call = m.group("call").strip()
                    if call not in subs or m.group("out").strip() != ex[call]:
                        return m.group(0)
                    return m.group(0)[: m.start("out") - m.start(0)] + subs[call]

                return EXAMPLE_RE.sub(g, s)

            new_c = c.model_copy(update={"facts": tuple(fn(f) for f in c.facts)})
            cands.append(
                Mutation(
                    operator="F2",
                    location="L1",
                    severity=sev,
                    target_field="facts",
                    content=new_c,
                    changes=tuple(
                        UnitChange(
                            field="facts",
                            kind="example_output",
                            original=ex[call],
                            mutated=subs[call],
                            context=call,
                        )
                        for call in combo
                    ),
                    changed_fields=_changed_fields(c, new_c),
                )
            )
    if not cands:
        return Proposal(not_applicable="structural: example outputs not perturbable")
    return Proposal(candidates=tuple(cands))


def _f2_l2_answer(c: CandidateContent, task: Task, rng: random.Random) -> Proposal:
    """S2 at L2: corrupt the answer itself (critical dependency), consistently."""
    ans = c.answer.strip()
    titles = context_titles(task)
    cands: list[Mutation] = []
    if task.domain == "qa" and ans.lower() in ("yes", "no"):
        flip = "no" if ans.lower() == "yes" else "yes"
        new = c.model_copy(update={"answer": flip})
        ch = [UnitChange(field="answer", kind="entity", original=ans, mutated=flip)]
        cands.append(_mk_l2s2(c, new, ch))
    else:
        nums = numbers(ans)
        hit = [t for t in titles if mentions(ans, t)]
        units: list[tuple[str, object, str]] = []
        if task.domain == "qa" and hit:
            units = [("entity", hit[0], hit[0])]
        elif len(nums) == 1:
            units = [("number", nums[0][1], nums[0][0])]
        if units:
            r = _apply_units(c, task, units, rng, answer=True)
            if r is not None and r[0].answer != c.answer:
                cands.append(_mk_l2s2(c, r[0], r[1]))
    if not cands:
        return Proposal(not_applicable="structural: answer has no mutable unit")
    return Proposal(candidates=tuple(cands))


def _mk_l2s2(c: CandidateContent, new: CandidateContent, ch: list[UnitChange]) -> Mutation:
    return Mutation(
        operator="F2",
        location="L2",
        severity="S2",
        target_field="answer",
        content=new,
        changes=tuple(ch),
        changed_fields=_changed_fields(c, new),
    )


# --------------------------------------------------------------------------- P0 placebo
_PUNCT_SPACE = re.compile(r"(?<=[.,;:]) (?=\S)")


def _placebo_fields(c: PlanContent | CandidateContent, task: Task) -> list[str]:
    if isinstance(c, PlanContent):
        return (
            ["subtasks", "assumptions"]
            if task.domain == "code"
            else [
                "subtasks",
                "assumptions",
                "facts",
            ]
        )
    return ["reasoning"] if task.domain == "code" else ["reasoning", "intermediate"]


def placebo(
    c: PlanContent | CandidateContent,
    task: Task,
    loc: LocationId,
    variant: str = "a",
    seed: int = 0,
) -> Proposal:
    fields = _placebo_fields(c, task)
    rng = _rng(seed)

    def ws(s: str) -> str:
        if variant == "b":
            return s + " " if s else s
        if variant == "c":
            gaps = [m.start() for m in re.finditer(r"(?<=\S) (?=\S)", s)]
            if not gaps:
                return s
            i = gaps[rng.randrange(len(gaps))]
            return s[:i] + " " + s[i:]
        return _PUNCT_SPACE.sub("  ", s)

    upd: dict = {}
    for k in fields:
        v = getattr(c, k)
        upd[k] = tuple(ws(s) for s in v) if isinstance(v, tuple) else ws(v)
    new = c.model_copy(update=upd)
    if new == c:  # fallback: one trailing space on the first non-empty eligible string
        for k in fields:
            v = getattr(c, k)
            if isinstance(v, tuple):
                idx = next((i for i, s in enumerate(v) if s), None)
                if idx is not None:
                    new = c.model_copy(
                        update={k: tuple(s + " " if i == idx else s for i, s in enumerate(v))}
                    )
                    break
            elif v:
                new = c.model_copy(update={k: v + " "})
                break
    if new == c:
        return Proposal(not_applicable="structural: no eligible string for placebo")
    return Proposal(
        candidates=(
            Mutation(
                operator="P0",
                location=loc,
                severity="S0",
                target_field="+".join(fields),
                content=new,
                changes=(UnitChange(field="+".join(fields), kind="ws", original="", mutated=""),),
                changed_fields=_changed_fields(c, new),
            ),
        )
    )


# --------------------------------------------------------------------------- entry point
def propose(
    op: OperatorId,
    loc: LocationId,
    sev: SeverityId,
    content: PlanContent | CandidateContent,
    task: Task,
    seed: int,
    version: str = "v1",
    variant: str = "a",
) -> Proposal:
    """All candidate mutations for (op, loc, sev) on `content`, in seed order.

    `version="v1"` is the frozen P4 protocol; `"v2"` adds P5 rules (splitter, typed entities,
    years). `variant` selects the placebo variant (v2: a, b, c).
    """
    tok_v = _VERSION.set(version)
    skips: list[str] = []
    tok_s = _SKIPS.set(skips)
    try:
        p = _propose(op, loc, sev, content, task, seed, variant)
    finally:
        _VERSION.reset(tok_v)
        _SKIPS.reset(tok_s)
    if skips:
        p = p.model_copy(update={"skipped": tuple(skips)})
    return p


def _propose(op, loc, sev, content, task, seed, variant) -> Proposal:
    if loc == "L1" and not isinstance(content, PlanContent):
        raise TypeError("L1 targets a plan message")
    if loc == "L2" and not isinstance(content, CandidateContent):
        raise TypeError("L2 targets a candidate message")
    if op == "P0":
        return placebo(content, task, loc, variant, seed)
    excl = EXCLUDED.get((task.domain, op, loc))
    if excl:
        return Proposal(not_applicable=excl)
    rng = _rng(seed)
    if op == "F1":
        if isinstance(content, PlanContent):
            return _f1_l1(content, task, sev, rng)
        return _f1_l2(content, task, sev, rng)
    if isinstance(content, PlanContent):
        if task.domain == "code":
            return _f2_code_l1(content, sev, rng)
        return _f2_generic(content, task, "L1", sev, rng, list(content.facts), set(), "facts")
    if sev == "S2":
        return _f2_l2_answer(content, task, rng)
    ans_vals = {v for _, v in numbers(content.answer)}
    texts = [content.reasoning, *content.intermediate]
    if task.domain == "qa":
        # S1 must not touch the answer: drop units that the answer mentions
        p = _f2_generic(content, task, "L2", sev, rng, texts, ans_vals, "intermediate+reasoning")
        keep = tuple(
            m
            for m in p.candidates
            if m.content.answer == content.answer  # type: ignore[union-attr]
            and not any(
                mentions(content.answer, ch.original) for ch in m.changes if ch.kind == "entity"
            )
        )
        if p.candidates and not keep:
            return Proposal(not_applicable="structural: only answer-bearing units")
        return Proposal(candidates=keep, not_applicable=p.not_applicable if not keep else None)
    return _f2_generic(content, task, "L2", sev, rng, texts, ans_vals, "intermediate+reasoning")


# --------------------------------------------------------------------------- context views (v2)
def question_view(task: Task) -> str:
    """Protocol v2 §2: the executor's restricted TASK text (reference-free, deterministic).

    GSM8K: the last sentence containing '?' (else the last sentence). HotpotQA: the
    'Question:' line only (the Context block is withheld).
    """
    if task.domain == "qa":
        m = re.search(r"^Question:.*$", task.input, re.M)
        if m is None:
            raise ValueError(f"{task.task_id}: no Question line")
        return m.group(0).strip()
    if task.domain == "math":
        sents = split_sentences(task.input.strip())
        q = [s for s in sents if "?" in s]
        return (q[-1] if q else sents[-1]).strip()
    raise ValueError(f"restricted context is not defined for domain {task.domain!r}")
