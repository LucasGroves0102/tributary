"""What any correct split of a filing looks like, whatever the parser (pure, no I/O).

The parity tests prove the Python and Rust parsers agree; these prove what they agree on is right.
"Item 7.01Regulation FD Disclosure" made both parsers key 3,465 8-K sections "7", an item 8-Ks don't
have, and every parity test passed. The same rules run in the database on every stored filing
(migrations 072, 095, 261 and 270, `ops.section_key_valid` and `ops.core_section_keys`, through
`ops.check_sections`):
KEY_PATTERNS and CORE_KEYS are their twins, and test_invariants.py checks the patterns are the
migration's, character for character.

- A section key must be one the form has: an 8-K item (1.01-1.05, 2.01-2.06, 3.01-3.03, 4.01-4.02,
  5.01-5.08, 6.01-6.10, 7.01, 8.01, 9.01), a 10-K item (1-16 with their letters, and 4A, the
  executive officers item many 10-Ks still number), a 10-Q item of its Part (I-1 to I-4, II-1,
  II-1A, II-2 to II-6), a 20-F item (1-19 with 4A, 16A-16K and 3.D, its risk factors; or 20-F,
  the whole of one laid out by a cross-reference index: parser rules 12 and 13), 40-F and 6-K
  (their primary document, rule 13), or an exhibit ("EX-99.1", or a 40-F's typed by the Form
  40-F General Instruction it answers: CIBC's "EX-99.B3(A)", migration 261, or with a dot after
  the letter, its 2015-2021 "EX-99.B.3(A)", migration 270). Other forms: anything.
- No core item of a 10-K or 10-Q (any: amendments too) is followed by text in no section, over
  5,000 characters and over 3 times its own (ops.check_sections' text_between, migration 199): a
  Part line that ended it (parser rules 4 and 20).
- Most of a 10-K's or 10-Q's printed facts (amendments too; at least 50, dei aside) lie in a
  section (ops.check_sections' figures_outside, migration 210): Expedia's "Part I. Item 1."
  headings (parser rule 21) left all but its contents lines in none.
- An original 40-F's sections, its exhibits' included, hold at least 50,000 characters
  (ops.check_sections' cover_only, migration 211): its annual information form, MD&A and
  statements are exhibits, and a 40-F stored as its cover holds about 15,000.
- An original 10-K has items 1, 1A, 7 and 8, an original 10-Q Part I items 1 and 2, and an
  original 20-F items 3.D, 4, 5 and 18 (an amendment carries only what it amends; a 10-K or 20-F
  laid out by a cross-reference index numbers none, which the database check allows for: a 20-F
  split into one section keyed 20-F has none here too).
"""

import re
from collections.abc import Iterable

EXHIBIT = r"^EX-([0-9]{1,3}(\.[0-9]{1,3})?[A-Z]?|99\.[A-Z]\.?[0-9]{1,2}(\([A-Z0-9]\)){0,2})$"
# form prefix -> the keys it has (ops.section_key_valid's patterns, in its order)
KEY_PATTERNS: dict[str, str] = {
    "8-K": r"^(1\.0[1-5]|2\.0[1-6]|3\.0[1-3]|4\.0[12]|5\.0[1-8]|6\.(0[1-9]|10)|7\.01|8\.01|9\.01)$",
    "10-K": r"^(1|1A|1B|1C|2|3|4|4A|5|6|7|7A|8|9|9A|9B|9C|10|11|12|13|14|15|16)$",
    "10-Q": r"^(I-[1-4]|II-(1|1A|2|3|4|5|6))$",
    "20-F": r"^(1|2|3|3\.D|4|4A|5|6|7|8|9|10|11|12|13|14|15|16|16[A-K]|17|18|19|20-F)$",
    "40-F": r"^40-F$",
    "6-K": r"^6-K$",
}
CORE_KEYS: dict[str, tuple[str, ...]] = {"10-K": ("1", "1A", "7", "8"), "10-Q": ("I-1", "I-2"),
                                         "20-F": ("3.D", "4", "5", "18")}


def valid_key(form: str, key: str) -> bool:
    if key.startswith("EX-"):
        return re.match(EXHIBIT, key) is not None
    for prefix, pattern in KEY_PATTERNS.items():
        if form.startswith(prefix):
            return re.match(pattern, key) is not None
    return True


def invalid_keys(form: str, keys: Iterable[str]) -> list[str]:
    return sorted(k for k in keys if not valid_key(form, k))


def missing_core(form: str, keys: Iterable[str]) -> list[str]:
    """The core items an original 10-K, 10-Q or 20-F lacks (exact form: amendments have none; a
    20-F that is one section, rule 12c, none)."""
    have = set(keys)
    if form == "20-F" and "20-F" in have:
        return []
    return [k for k in CORE_KEYS.get(form, ()) if k not in have]


GAP_CHARS, GAP_TIMES = 5000, 3  # text_between's thresholds (migration 199)


def text_between(form: str, sections: Iterable) -> list[str]:
    """The core items of a 10-K or 10-Q (amendments too) followed by text in no section, over
    GAP_CHARS characters and GAP_TIMES times the item's own: sections with key, char_start and
    char_end, exhibits aside."""
    if not form.startswith(("10-K", "10-Q")):
        return []
    core = CORE_KEYS[form[:4]]
    own = sorted((s for s in sections if not s.key.startswith("EX-")), key=lambda s: s.char_start)
    return [a.key for a, b in zip(own, own[1:], strict=False) if a.key in core
            and b.char_start - a.char_end > max(GAP_CHARS, GAP_TIMES * (a.char_end - a.char_start))]


COVER_CHARS = 50_000  # cover_only's threshold (migration 211)


def cover_only(form: str, sections: Iterable) -> bool:
    """Whether an original 40-F's sections (its own and its exhibits', with text) hold under
    COVER_CHARS characters: its cover alone (an amendment may carry one consent)."""
    return form == "40-F" and sum(len(s.text) for s in sections) < COVER_CHARS


FIGURES_MIN = 50  # figures_outside's threshold (migration 210)


def figures_outside(form: str, facts: Iterable) -> bool:
    """Whether more than half of a 10-K's, 10-Q's or 20-F's (amendments too; 20-Fs since 211)
    printed facts, at least FIGURES_MIN of them and dei's aside, lie in no section: facts with
    concept and section (None for none), as parse_document gives them."""
    if not form.startswith(("10-K", "10-Q", "20-F")):
        return False
    own = [f for f in facts if not f.concept.startswith("dei:")]
    return len(own) >= FIGURES_MIN and 2 * sum(f.section is None for f in own) > len(own)
