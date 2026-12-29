"""Checks a text against the brand rules.

These are keyword checks: they catch obvious problems, but cannot judge meaning.
Subtle claims are left to the qa-reviewer.
"""

import re
import unicodedata
from collections.abc import Iterable
from typing import Literal

from campaign_studio.models import Brand, BrandCheckResult, Violation

TextKind = Literal["slogan", "post"]

# Same format as banned_words in the brand file: a final * matches any ending.
HEALTH_TERMS = (
    "health*",
    "good for you",
    "detox*",
    "weight loss",
    "cures",
    "immun*",
    "antioxidant*",
    "sănăt*",
    "pierdere în greutate",
    "vindec*",
    "imunit*",
    "antioxidanț*",
    "energizant*",
)


def check_brand_rules(text: str, kind: TextKind, brand: Brand) -> BrandCheckResult:
    """Return every rule `text` breaks. Only errors make the check fail."""
    if not text.strip():
        raise ValueError("text must not be empty")
    normalized = _normalize(text)
    violations: list[Violation] = []

    for term in _find_terms(normalized, brand.banned_words):
        violations.append(
            Violation(rule="banned_words", severity="error", message=f"Banned word: {term}")
        )

    if kind == "slogan" and brand.max_slogan_words is not None:
        count = _count_words(text)
        if count > brand.max_slogan_words:
            violations.append(
                Violation(
                    rule="max_slogan_words",
                    severity="error",
                    message=f"Slogan has {count} words; the maximum is {brand.max_slogan_words}",
                )
            )

    if brand.check_health_claims:
        for term in _find_terms(normalized, HEALTH_TERMS):
            violations.append(
                Violation(
                    rule="no_health_claims",
                    severity="warning",
                    message=f"Possible health claim: {term}",
                )
            )

    mention = brand.required_mention
    # Searched anywhere in the text, so "#RitualDeDimineață" counts too.
    if kind == "post" and mention and not any(_normalize(w) in normalized for w in mention.words):
        violations.append(
            Violation(
                rule="required_mention",
                severity="warning",
                message=f"The post does not seem to mention {mention.topic}",
            )
        )

    passed = not any(violation.severity == "error" for violation in violations)
    return BrandCheckResult(passed=passed, violations=violations)


def _normalize(text: str) -> str:
    """Lowercase, remove diacritics and split hashtags such as #BestEver."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", plain)
    return split.replace("_", " ").casefold()


def _find_terms(normalized_text: str, terms: Iterable[str]) -> list[str]:
    """Return the matching words from the text, each listed once."""
    matches = (_term_pattern(term).search(normalized_text) for term in terms)
    return list(dict.fromkeys(match.group() for match in matches if match))


def _term_pattern(term: str) -> re.Pattern[str]:
    ending = r"\w*" if term.endswith("*") else ""
    words = _normalize(term.removesuffix("*")).split()
    # Words may be joined or hyphenated: "best ever", "best-ever", "#bestever".
    body = r"[\s\-]*".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w){body}{ending}(?!\w)")


def _count_words(text: str) -> int:
    """Count words, ignoring standalone punctuation such as a dash."""
    return sum(any(char.isalnum() for char in part) for part in text.split())
