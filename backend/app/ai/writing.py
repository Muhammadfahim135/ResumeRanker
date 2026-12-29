"""Judges and rewrites resume bullet points with explicit language rules."""

import re
from dataclasses import dataclass, field

_IRREGULAR = {
    "building": "built", "writing": "wrote", "leading": "led", "making": "made", "running": "ran",
    "teaching": "taught", "overseeing": "oversaw", "selling": "sold", "keeping": "kept",
    "setting": "set", "giving": "gave", "taking": "took", "driving": "drove", "growing": "grew",
    "finding": "found", "bringing": "brought", "holding": "held", "meeting": "met",
    "dealing": "dealt with", "doing": "did", "getting": "obtained", "buying": "bought",
    "choosing": "chose", "drawing": "drew", "speaking": "spoke", "understanding": "understood",
}
_REGULAR = """achieving administering advising allocating analysing analyzing answering applying
arranging assembling assessing assigning assisting auditing automating balancing briefing budgeting
calculating checking coaching coding collaborating collecting communicating compiling completing
conducting configuring consolidating constructing consulting contributing controlling converting
coordinating counselling counseling creating customising customizing debugging delivering deploying
designing developing diagnosing directing distributing documenting editing enforcing engineering
enhancing ensuring establishing estimating evaluating examining executing expanding facilitating
filing fixing forecasting generating guiding handling identifying implementing improving increasing
initiating inspecting installing integrating interviewing introducing investigating launching
liaising maintaining managing marketing measuring mentoring migrating modelling modeling monitoring
negotiating onboarding operating optimising optimizing ordering organising organizing performing
planning preparing presenting processing producing programming promoting providing publishing
recommending reconciling recording recruiting reducing refactoring reporting researching resolving
responding reviewing scheduling screening securing serving sourcing streamlining supervising
supplying supporting testing tracking training translating troubleshooting updating upgrading
validating verifying visualising visualizing""".split()
_KEEP_DOUBLE = {"planning": "planned", "controlling": "controlled", "programming": "programmed",
                "counselling": "counselled", "modelling": "modelled", "budgeting": "budgeted"}


def past_tense(gerund: str) -> str | None:
    word = gerund.lower()
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if word in _KEEP_DOUBLE:
        return _KEEP_DOUBLE[word]
    if word not in _REGULAR:
        return None
    stem = word[:-3]
    if stem.endswith("y") and stem[-2] not in "aeiou":
        return stem[:-1] + "ied"
    return stem + "ed"


ACTION_VERBS = (
    {past_tense(w).split()[0] for w in (*_REGULAR, *_IRREGULAR)}
    | {w[:-3] for w in _REGULAR} | {w[:-3] + "e" for w in _REGULAR}
    | set("""accelerated accomplished authored awarded boosted championed closed co-authored
    collaborated consolidated cut decreased doubled earned eliminated exceeded formulated founded
    halved headed influenced mastered modernised modernized orchestrated overhauled partnered
    pioneered raised ranked rebuilt redesigned refined reorganised reorganized replaced restructured
    revamped saved scaled shipped simplified solved spearheaded standardised standardized
    strengthened surpassed trained transformed tripled won worked analysed analyzed built wrote led
    ran taught""".split())
) - {"worked", "assist", "handled"}

_WEAK_OPENERS = [
    (re.compile(r"^(?:i\s+(?:was|am)\s+|was\s+)?(?:responsible|accountable)\s+for\s+", re.I), "Handled "),
    (re.compile(r"^(?:my\s+)?(?:duties|responsibilities|tasks)\s+(?:included?|were|involved)\s*:?\s*", re.I),
     "Handled "),
    (re.compile(r"^(?:i\s+)?(?:was\s+)?tasked\s+with\s+", re.I), "Handled "),
    (re.compile(r"^(?:i\s+)?(?:was|were|been)\s+(?:involved|engaged)\s+in\s+", re.I), "Contributed to "),
    (re.compile(r"^(?:i\s+)?(?:worked|working)\s+(?:on|with)\s+", re.I), "Contributed to "),
    (re.compile(r"^(?:i\s+)?participated\s+in\s+", re.I), "Contributed to "),
    (re.compile(r"^(?:i\s+)?(?:helped|assisted)\s+(?:with|in)\s+", re.I), "Supported "),
]
_FIRST_PERSON = re.compile(r"^(?:i|we)\s+(?:have\s+)?(?=[a-z])", re.I)
_VAGUE = re.compile(
    r"\b(?:various|several|many|etc\.?|stuff|things|some|a lot of|numerous|different kinds of|"
    r"day[- ]to[- ]day|as needed|hard[- ]?working|go-getter|synergy|think outside the box)\b", re.I)
HAS_NUMBER = re.compile(r"\d|\b(?:doubled|tripled|halved|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                        r"twenty|thirty|forty|fifty|dozens?|hundreds?|thousands?|millions?|billions?)\b", re.I)
PLACEHOLDER = "[add a result you can verify, such as a number, time saved or scale]"


@dataclass
class BulletReview:
    original: str
    issues: list[str] = field(default_factory=list)
    suggestion: str | None = None
    has_metric: bool = False
    starts_with_action: bool = False

    @property
    def is_strong(self) -> bool:
        return not self.issues


def review_bullet(text: str) -> BulletReview:
    original = re.sub(r"\s+", " ", text).strip()
    review = BulletReview(original, has_metric=bool(HAS_NUMBER.search(original)))
    rewritten = original
    weak = False
    for pattern, replacement in _WEAK_OPENERS:
        match = pattern.match(rewritten)
        if not match:
            continue
        weak = True
        rest = rewritten[match.end():]
        first, _, tail = rest.partition(" ")
        verb = past_tense(first.strip(","))
        if verb:
            rewritten = f"{verb.capitalize()} {tail}".strip()
            # "managing X and leading Y" keeps the same tense throughout.
            rewritten = re.sub(
                r"\b(and|,)\s+(\w+ing)\b",
                lambda m: f"{m.group(1)} {past_tense(m.group(2)) or m.group(2)}", rewritten, count=2)
        else:
            rewritten = replacement + rest
        break
    if weak:
        review.issues.append("Opens with a passive phrase instead of what was done.")
    elif _FIRST_PERSON.match(rewritten):
        rewritten = _FIRST_PERSON.sub("", rewritten)
        rewritten = rewritten[:1].upper() + rewritten[1:]
        review.issues.append("Written in the first person; resumes leave out \"I\".")

    first_word = re.sub(r"[^a-z-]", "", rewritten.split(" ", 1)[0].lower())
    review.starts_with_action = first_word in ACTION_VERBS and not weak
    if not review.starts_with_action and not review.issues:
        review.issues.append("Does not start with an action verb.")
    vague = _VAGUE.search(original)
    if vague:
        review.issues.append(f"\"{vague.group(0)}\" is vague; name the specifics.")
    words = len(original.split())
    if words > 38:
        review.issues.append(f"Long at {words} words; split it or cut it to about 25.")
    elif words < 5:
        review.issues.append("Too short to show what was done and why it mattered.")
    if not review.has_metric:
        review.issues.append("Shows no measurable result.")
        rewritten = f"{rewritten.rstrip('. ')}, {PLACEHOLDER}"
    if rewritten != original:
        review.suggestion = rewritten
    return review
