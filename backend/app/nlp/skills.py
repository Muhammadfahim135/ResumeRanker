"""Skill taxonomy, extraction and normalisation."""

import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.nlp.resources import DATA_DIR, once, spacy


@dataclass(frozen=True)
class SkillDef:
    name: str
    category: str
    kind: str
    aliases: tuple[str, ...]
    ambiguous: bool


@dataclass
class FoundSkill:
    name: str
    category: str
    kind: str
    confidence: float
    sections: list[str] = field(default_factory=list)
    evidence: str | None = None


@lru_cache
def taxonomy() -> dict[str, SkillDef]:
    skills: dict[str, SkillDef] = {}
    category, kind = "Other", "technical"
    for raw in (DATA_DIR / "skills.txt").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            category, kind = (part.strip() for part in line.strip("[]").rsplit(":", 1))
            continue
        name, _, aliases = line.partition("|")
        name = name.strip()
        ambiguous = name.startswith("!")
        name = name.lstrip("!")
        skills[name] = SkillDef(
            name, category, kind, tuple(a.strip() for a in aliases.split(",") if a.strip()), ambiguous
        )
    return skills


@lru_cache
def _alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for skill in taxonomy().values():
        for alias in skill.aliases:
            index.setdefault(alias.lower(), skill.name)
    # A canonical name always wins over someone else's alias.
    index.update({name.lower(): name for name in taxonomy()})
    return index


@lru_cache
def related_groups() -> list[frozenset[str]]:
    groups = []
    for raw in (DATA_DIR / "related_skills.txt").read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.startswith("#"):
            names = frozenset(n.strip() for n in raw.split(","))
            unknown = names - taxonomy().keys()
            if unknown:
                raise ValueError(f"related_skills.txt names unknown skills: {sorted(unknown)}")
            groups.append(names)
    return groups


def related_to(name: str) -> set[str]:
    return set().union(*(g for g in related_groups() if name in g)) - {name}


@lru_cache
def _implied() -> dict[str, frozenset[str]]:
    implied: dict[str, frozenset[str]] = {}
    for raw in (DATA_DIR / "implied_skills.txt").read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.startswith("#"):
            broader, _, names = raw.partition(":")
            specific = frozenset(n.strip() for n in names.split(","))
            unknown = ({broader} | specific) - taxonomy().keys()
            if unknown:
                raise ValueError(f"implied_skills.txt names unknown skills: {sorted(unknown)}")
            implied[broader] = specific
    return implied


def proven_by(name: str) -> frozenset[str]:
    """Skills that cannot be used without this one, such as AWS Lambda for AWS."""
    return _implied().get(name, frozenset())


def normalise_skill(raw: str) -> str:
    """Canonical name for a skill typed by a person; unknown skills are kept as written."""
    text = re.sub(r"\s+", " ", raw).strip(" .,;:•")
    return _alias_index().get(text.lower(), text)


def skill_info(name: str) -> tuple[str, str]:
    """(category, kind) of a canonical name."""
    skill = taxonomy().get(name)
    return (skill.category, skill.kind) if skill else ("Other", "technical")


# --- Matching ----------------------------------------------------------------------------------


@once
def _matcher():
    nlp, PhraseMatcher = spacy().blank("en"), spacy().matcher.PhraseMatcher  # noqa: N806
    loose = PhraseMatcher(nlp.vocab, attr="LOWER")
    exact = PhraseMatcher(nlp.vocab, attr="ORTH")
    for skill in taxonomy().values():
        phrases = [*skill.aliases] if skill.ambiguous else [skill.name, *skill.aliases]
        if phrases:
            loose.add(skill.name, [nlp.make_doc(p) for p in phrases])
        if skill.ambiguous:
            exact.add(skill.name, [nlp.make_doc(skill.name)])
    return nlp, loose, exact


def _pad(text: str) -> str:
    """Separate punctuation the tokenizer would otherwise glue to a skill name."""
    text = re.sub(r"(?<=[\w+#])([/|;,()\[\]:])(?=\w)", r" \1 ", text)
    return re.sub(r"(?i)\bci \/ cd\b", "CI/CD", text)


def match_line(line: str, *, in_skill_section: bool) -> list[tuple[str, bool]]:
    """Canonical skills mentioned in one line, as (name, came from an ambiguous word)."""
    nlp, loose, exact = _matcher()
    doc = nlp.make_doc(_pad(line))
    spans = [(end - start, start, end, nlp.vocab.strings[key]) for key, start, end in loose(doc)]
    taken: set[int] = set()
    found: dict[str, bool] = {}
    # Longest match first, so "React Native" is not also counted as "React".
    for _, start, end, name in sorted(spans, key=lambda s: (-s[0], s[1])):
        if taken.isdisjoint(range(start, end)):
            taken.update(range(start, end))
            found.setdefault(name, False)
    confident = len(found)
    if in_skill_section or confident >= 2:
        for key, start, end in exact(doc):
            if taken.isdisjoint(range(start, end)):
                taken.update(range(start, end))
                found.setdefault(nlp.vocab.strings[key], True)
    return list(found.items())


def _quote(line: str, name: str) -> str:
    """The line as evidence, without a sentence that only continues on the next line."""
    text = line.strip("• \t")[:280]
    whole = text[: text.rfind(". ") + 1]
    if whole and text[-1] not in ".!?" and name in {n for n, _ in match_line(whole, in_skill_section=False)}:
        return whole
    return text


def extract_skills(sections: dict[str, str]) -> list[FoundSkill]:
    """Find skills in each section and score confidence by where and how often they appear.

    Listed in a skills section: 0.80. Shown in experience, projects or certifications: 0.75.
    Mentioned elsewhere: 0.60. Every additional section adds 0.10, up to 0.98. Everyday words
    ("Go", "C") lose 0.15.
    """
    found: dict[str, FoundSkill] = {}
    ambiguous: set[str] = set()
    base = {"skills": 0.80, "experience": 0.75, "projects": 0.75, "certifications": 0.75}
    for section, text in sections.items():
        if section in ("references", "interests"):
            continue
        for line in text.split("\n"):
            for name, is_ambiguous in match_line(line, in_skill_section=section == "skills"):
                category, kind = skill_info(name)
                skill = found.setdefault(name, FoundSkill(name, category, kind, 0.0))
                if section not in skill.sections:
                    skill.sections.append(section)
                # Prefer evidence that shows the skill in use over a bare list.
                if skill.evidence is None or (
                    section in ("experience", "projects") and skill.sections[0] == "skills"
                    and len(skill.sections) == 2
                ):
                    skill.evidence = _quote(line, name)
                if is_ambiguous:
                    ambiguous.add(name)
    for skill in found.values():
        score = max(base.get(s, 0.60) for s in skill.sections) + 0.10 * (len(skill.sections) - 1)
        if skill.name in ambiguous:
            score -= 0.15
        skill.confidence = round(min(score, 0.98), 2)
    return sorted(found.values(), key=lambda s: (-s.confidence, s.name.lower()))


@lru_cache
def _alias_pattern() -> re.Pattern[str]:
    aliases = [
        alias
        for skill in taxonomy().values()
        for alias in skill.aliases
        # Only true synonyms of technical skills; broad ones ("dashboards") stay as written.
        if skill.kind == "technical" and (len(alias) <= 5 or skill.name.lower()[:3] == alias[:3]
                                          or " " in alias)
    ]
    aliases.sort(key=len, reverse=True)
    body = "|".join(re.escape(a) for a in aliases)
    return re.compile(rf"(?<![\w.+#-])(?:{body})(?![\w+#-])", re.IGNORECASE)


def canonicalise_aliases(text: str) -> str:
    """Rewrite synonyms to one spelling, so "k8s" and "Kubernetes" share a term."""
    index = _alias_index()
    return _alias_pattern().sub(lambda m: index[m.group(0).lower()], text)
