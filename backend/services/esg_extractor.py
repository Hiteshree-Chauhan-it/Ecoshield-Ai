"""
ESG Attribute Extraction Engine — ESG Fraud Detection System
------------------------------------------------------------
Converts raw PDF text into structured ESG data.
Method: regex + keyword matching + proximity scoring.
No external NLP libraries. Pure Python stdlib only.

Extracts 17 fields across 4 ESG categories:

  Environmental (E) — 6 fields
      scope_1_emissions, scope_2_emissions, scope_3_emissions,
      total_ghg_emissions, energy_consumption, renewable_energy_percent

  Social (S) — 4 fields
      total_employees, female_employees_percent,
      employee_turnover_rate, lost_time_injury_rate

  Governance (G) — 3 fields
      board_independence_percent, female_board_percent, ceo_pay_ratio

  Financial (F) — 4 fields
      total_revenue, capex, green_capex, green_capex_percent

Public API:
    extract_esg_attributes(text: str) -> dict
"""

import re
from dataclasses import dataclass
from typing import Any, Optional

from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NOT_MENTIONED: str = "Not Mentioned"

# Number multipliers for scale words
_SCALE_MULTIPLIERS: dict[str, float] = {
    "billion":  1e9,
    "bn":       1e9,
    "million":  1e6,
    "mn":       1e6,
    "thousand": 1e3,
    "k":        1e3,
    "gt":       1e9,    # gigatonne
    "mt":       1e6,    # megatonne
    "kt":       1e3,    # kilotonne
}

# ---------------------------------------------------------------------------
# Regex patterns — defined ONCE
# ---------------------------------------------------------------------------

# Sentence boundary: split after .?! followed by whitespace then uppercase/digit.
_SENT_BOUNDARY_RE = re.compile(r'(?<=[.!?])\s+(?=[A-Z\d])')

# Number regex: captures currency prefix, main value, optional scale word, optional unit
_NUMBER_RE = re.compile(
    r'(?:USD\s*|US\$\s*|\$\s*|€\s*|£\s*)?'
    r'(?P<num>[\d]{1,3}(?:,\d{3})*(?:\.\d+)?|\d+\.\d+|\d+)'
    r'(?:\s*(?P<scale>billion|million|thousand|bn|mn|gt|mt|kt|k\b))?'
    r'(?:\s*(?P<unit>%|tco2e|co2e|tco2|mwh|gwh|twh|gj|tj|pj|kj|mj|'
    r'tonnes?|tons?|employees?|workers?|x\b))?',
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Abbreviation handling — defined ONCE
# ---------------------------------------------------------------------------

_ABBREVIATIONS: frozenset[str] = frozenset({
    "e.g", "i.e", "vs", "etc", "dr", "mr", "ms", "mrs",
    "prof", "fig", "no", "eq", "approx", "est", "dept",
    "corp", "inc", "ltd", "co", "st", "ave", "jan", "feb",
    "mar", "apr", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
})


def _is_abbreviation_boundary(text: str, match_start: int) -> bool:
    """
    Return True if the period before match_start belongs to an abbreviation.
    Looks back at the word immediately preceding the punctuation.

    Args:
        text       : The full line being scanned.
        match_start: Start index of the regex match in text.

    Returns:
        True if this boundary should NOT be treated as a sentence split.
    """
    prefix = text[:match_start].rstrip()
    last_word_match = re.search(r'(\b\w[\w.]+)$', prefix)
    if last_word_match:
        word = last_word_match.group(1).rstrip('.').lower()
        if word in _ABBREVIATIONS:
            return True
    return False


# ---------------------------------------------------------------------------
# Sentence splitter — defined ONCE
# ---------------------------------------------------------------------------

def _split_sentences(text: str) -> list[str]:
    """
    Split raw text into individual sentences.

    Uses a two-step approach:
      1. _SENT_BOUNDARY_RE finds candidate split points after .?!
      2. _is_abbreviation_boundary() filters false positives like "Dr. Smith"

    Args:
        text: Raw text, may contain \\f page separators from pdf_extractor.

    Returns:
        List of cleaned sentence strings.
    """
    text = text.replace('\f', '\n').replace('\r\n', '\n').replace('\r', '\n')

    sentences: list[str] = []

    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue

        splits = [0]
        for m in _SENT_BOUNDARY_RE.finditer(line):
            if not _is_abbreviation_boundary(line, m.start()):
                splits.append(m.end())
        splits.append(len(line))

        for i in range(len(splits) - 1):
            part = line[splits[i]:splits[i + 1]].strip()
            if part:
                sentences.append(part)

    return sentences


# ---------------------------------------------------------------------------
# Field configuration dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _FieldConfig:
    """
    Extraction rules for one ESG field.

    Attributes:
        name              : Output key name in the result dict.
        category          : E / S / G / Financial.
        primary_keywords  : High-signal phrases. Match → base confidence 1.0.
        secondary_keywords: Broader phrases. Match → base confidence 0.6.
        unit_hint         : Canonical unit string written to output.
        unit_keywords     : Words that confirm the right unit context.
        is_percent        : If True, sanity-check value is in [0, 100].
    """
    name: str
    category: str
    primary_keywords: tuple[str, ...]
    secondary_keywords: tuple[str, ...]
    unit_hint: str
    unit_keywords: tuple[str, ...]
    is_percent: bool = False


# ---------------------------------------------------------------------------
# Field catalogue — 17 fields total
# ---------------------------------------------------------------------------

_FIELDS: tuple[_FieldConfig, ...] = (

    # ── Environmental ──────────────────────────────────────────────────────
    _FieldConfig(
        name="scope_1_emissions",
        category="E",
        primary_keywords=(
            "scope 1 emissions", "scope 1 ghg", "scope i emissions",
            "direct greenhouse gas emissions", "direct ghg emissions",
            "scope 1 greenhouse gas",
        ),
        secondary_keywords=(
            "scope 1", "direct emissions", "stationary combustion",
        ),
        unit_hint="tCO2e",
        unit_keywords=("tco2e", "co2e", "tco2", "mt", "kt", "tonnes co2", "tons co2", "ghg"),
    ),

    _FieldConfig(
        name="scope_2_emissions",
        category="E",
        primary_keywords=(
            "scope 2 emissions", "scope 2 ghg", "scope ii emissions",
            "indirect emissions from electricity", "purchased electricity emissions",
            "location-based scope 2", "market-based scope 2",
        ),
        secondary_keywords=(
            "scope 2", "electricity-related emissions", "indirect ghg",
        ),
        unit_hint="tCO2e",
        unit_keywords=("tco2e", "co2e", "tco2", "mt", "kt", "tonnes co2", "tons co2"),
    ),

    _FieldConfig(
        name="scope_3_emissions",
        category="E",
        primary_keywords=(
            "scope 3 emissions", "scope 3 ghg", "scope iii emissions",
            "value chain emissions", "supply chain emissions",
            "upstream and downstream emissions",
        ),
        secondary_keywords=(
            "scope 3", "downstream emissions", "upstream emissions",
            "indirect value chain",
        ),
        unit_hint="tCO2e",
        unit_keywords=("tco2e", "co2e", "tco2", "mt", "kt", "tonnes co2", "tons co2"),
    ),

    _FieldConfig(
        name="total_ghg_emissions",
        category="E",
        primary_keywords=(
            "total ghg emissions", "total greenhouse gas emissions",
            "total carbon emissions", "combined scope 1 and 2",
            "combined scope 1, 2 and 3", "aggregate emissions",
            "total emissions scope 1 2 3", "gross ghg emissions",
        ),
        secondary_keywords=(
            "total emissions", "overall emissions", "gross emissions",
        ),
        unit_hint="tCO2e",
        unit_keywords=("tco2e", "co2e", "tco2", "mt", "kt", "tonnes co2"),
    ),

    _FieldConfig(
        name="energy_consumption",
        category="E",
        primary_keywords=(
            "total energy consumption", "total energy use",
            "total energy consumed", "energy usage",
            "total direct and indirect energy",
        ),
        secondary_keywords=(
            "energy consumption", "energy use", "electricity consumption",
            "fuel consumption",
        ),
        unit_hint="MWh",
        unit_keywords=("mwh", "gwh", "twh", "gj", "tj", "pj", "kj", "mj", "kwh"),
    ),

    _FieldConfig(
        name="renewable_energy_percent",
        category="E",
        primary_keywords=(
            "renewable energy percentage", "renewable electricity percentage",
            "share of renewable energy", "proportion of renewable",
            "renewable energy as a percentage", "renewable energy share",
            "% of energy from renewables",
        ),
        secondary_keywords=(
            "renewable energy", "clean energy share", "green energy percentage",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent", "proportion"),
        is_percent=True,
    ),

    # ── Social ─────────────────────────────────────────────────────────────
    _FieldConfig(
        name="total_employees",
        category="S",
        primary_keywords=(
            "total employees", "total workforce", "number of employees",
            "total headcount", "full-time employees", "total fte",
            "total staff", "workforce size", "employees worldwide",
            "global workforce",
        ),
        secondary_keywords=(
            "employees", "workforce", "staff", "headcount", "personnel",
        ),
        unit_hint="employees",
        unit_keywords=("employees", "workers", "staff", "fte", "headcount", "people"),
    ),

    _FieldConfig(
        name="female_employees_percent",
        category="S",
        primary_keywords=(
            "female employees", "women employees", "women in the workforce",
            "female workforce percentage", "gender diversity in workforce",
            "women representation in workforce", "% women employees",
            "percentage of female employees",
        ),
        secondary_keywords=(
            "women in workforce", "female workforce", "gender ratio",
            "gender balance",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent", "proportion"),
        is_percent=True,
    ),

    _FieldConfig(
        name="employee_turnover_rate",
        category="S",
        primary_keywords=(
            "employee turnover rate", "staff turnover rate",
            "voluntary turnover rate", "attrition rate",
            "employee attrition rate", "annual turnover rate",
        ),
        secondary_keywords=(
            "turnover rate", "attrition", "employee retention",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent"),
        is_percent=True,
    ),

    _FieldConfig(
        name="lost_time_injury_rate",
        category="S",
        primary_keywords=(
            "lost time injury rate", "ltir", "lti rate",
            "lost-time injury frequency rate", "ltifr",
            "lost time incident rate", "total recordable incident rate",
            "trir", "recordable injury rate",
        ),
        secondary_keywords=(
            "injury rate", "safety rate", "accident rate", "lti",
            "occupational injury rate",
        ),
        unit_hint="per million hours worked",
        unit_keywords=("per million", "per 100", "rate", "frequency", "hours worked"),
    ),

    # ── Governance ─────────────────────────────────────────────────────────
    _FieldConfig(
        name="board_independence_percent",
        category="G",
        primary_keywords=(
            "independent directors", "board independence",
            "independent board members", "percentage of independent directors",
            "proportion of independent directors",
            "non-executive independent directors",
        ),
        secondary_keywords=(
            "independent board", "board composition", "non-executive directors",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent", "proportion"),
        is_percent=True,
    ),

    _FieldConfig(
        name="female_board_percent",
        category="G",
        primary_keywords=(
            "women on the board", "female directors", "women directors",
            "board gender diversity", "female board members",
            "women board representation", "gender diversity on the board",
            "percentage of female board",
        ),
        secondary_keywords=(
            "women on board", "female board", "board diversity",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent", "proportion"),
        is_percent=True,
    ),

    _FieldConfig(
        name="ceo_pay_ratio",
        category="G",
        primary_keywords=(
            "ceo pay ratio", "ceo to median pay ratio",
            "chief executive pay ratio", "executive pay ratio",
            "ceo compensation ratio", "pay ratio",
        ),
        secondary_keywords=(
            "executive compensation ratio", "pay gap ratio",
        ),
        unit_hint="x (ratio)",
        unit_keywords=("x", "times", ":1", "ratio", "to median", "to average"),
    ),

    # ── Financial ──────────────────────────────────────────────────────────
    _FieldConfig(
        name="total_revenue",
        category="Financial",
        primary_keywords=(
            "total revenue", "net revenue", "total net revenue",
            "total sales", "net sales", "total net sales",
            "revenue for the year", "annual revenue",
        ),
        secondary_keywords=(
            "revenues", "sales revenue", "turnover",
        ),
        unit_hint="USD",
        unit_keywords=("usd", "us$", "$", "eur", "€", "gbp", "£", "million", "billion"),
    ),

    _FieldConfig(
        name="capex",
        category="Financial",
        primary_keywords=(
            "capital expenditure", "capital expenditures", "capex",
            "purchases of property plant and equipment",
            "investment in property plant and equipment",
            "total capital investment",
        ),
        secondary_keywords=(
            "ppe", "capital spending", "fixed asset investment",
        ),
        unit_hint="USD",
        unit_keywords=("usd", "us$", "$", "eur", "€", "gbp", "£", "million", "billion"),
    ),

    _FieldConfig(
        name="green_capex",
        category="Financial",
        primary_keywords=(
            "green capex", "green capital expenditure",
            "sustainable capex", "climate capex",
            "low-carbon capex", "taxonomy-aligned capex",
            "taxonomy aligned capital expenditure",
            "environmental capital expenditure",
        ),
        secondary_keywords=(
            "sustainable investment", "green investment", "clean capex",
        ),
        unit_hint="USD",
        unit_keywords=("usd", "us$", "$", "eur", "€", "gbp", "£", "million", "billion"),
    ),

    _FieldConfig(
        name="green_capex_percent",
        category="Financial",
        primary_keywords=(
            "green capex as a percentage", "sustainable capex percentage",
            "green capex ratio", "% of capex that is green",
            "taxonomy-aligned percentage of capex",
            "green share of capital expenditure",
        ),
        secondary_keywords=(
            "green capex share", "sustainable investment share",
            "proportion of capex",
        ),
        unit_hint="%",
        unit_keywords=("%", "percent", "proportion"),
        is_percent=True,
    ),
)

# Fast lookup by field name
_FIELD_MAP: dict[str, _FieldConfig] = {f.name: f for f in _FIELDS}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_number(match: re.Match) -> Optional[float]:
    """
    Convert a _NUMBER_RE match to a normalised float.

    Improvements over original:
      - Returns None for year-like values (1900–2100) directly from the
        raw token, before scale multiplication, so "2023 tCO2e" does not
        slip through as a valid emission figure.
      - Strips leading zeros that caused float('007') edge cases.

    Args:
        match: re.Match from _NUMBER_RE.

    Returns:
        Normalised float or None.
    """
    try:
        raw   = match.group('num').replace(',', '')
        value = float(raw)

        # Reject bare year tokens before applying any scale multiplier.
        # A scale word next to a year (e.g. "2023 million") is nonsensical
        # and also rejected here.
        scale = (match.group('scale') or '').strip().lower()
        if _is_year(value) and not scale:
            return None

        multiplier = _SCALE_MULTIPLIERS.get(scale, 1.0)
        return value * multiplier

    except (ValueError, TypeError, AttributeError):
        return None


def _best_number_from_text(
    text: str,
    config: _FieldConfig,
) -> tuple[Optional[float], str]:
    """
    Return the most contextually relevant number from a text snippet.

    Scoring system (higher = better candidate):

      Base priority from token structure
      ───────────────────────────────────
      scale word + unit keyword   → 30 pts   ("2.3 million tCO2e")
      scale word only             → 20 pts   ("2.3 million")
      unit keyword only           → 15 pts   ("45 tCO2e")
      plain number                →  0 pts   ("45000")

      Bonus points
      ────────────
      unit keyword confirmed in sentence context  → +10 pts
      value ≥ 1 000 (large realistic number)      →  +5 pts
      value ≥ 1 000 000                           →  +5 pts (stacks)

      Disqualifiers (candidate skipped entirely)
      ──────────────────────────────────────────
      value is None (parse failure)
      value == 0.0
      value is a calendar year (1900–2100) without a scale word
      value < min_value_for_field  (e.g. < 10 for non-percent fields)
      no unit keyword present AND field has required unit_keywords
        AND no scale word present  → skip (prevents "202" from "2025")

    Args:
        text  : Sentence or multi-sentence snippet to scan.
        config: Field configuration for contextual validation.

    Returns:
        (best_value, unit_string) or (None, "") if no valid number found.
    """
    text_lower    = text.lower()
    min_val       = _min_value_for_field(config)
    has_unit_ctx  = any(uk in text_lower for uk in config.unit_keywords)

    # Check whether this snippet has ANY year-string that might contaminate
    # plain-number extraction (e.g. "2025 interns").
    year_positions: set[tuple[int, int]] = {
        (m.start(), m.end()) for m in _YEAR_RE.finditer(text)
    }

    candidates: list[tuple[float, str, int]] = []  # (value, unit, score)

    for m in _NUMBER_RE.finditer(text):
        val = _parse_number(m)
        if val is None or val == 0.0:
            continue

        unit  = (m.group('unit')  or '').strip().lower()
        scale = (m.group('scale') or '').strip().lower()

        # ── Disqualifier 1: minimum value threshold ────────────────────────
        if val < min_val and not config.is_percent:
            continue

        # ── Disqualifier 2: plain number that overlaps a known year token ──
        # Catches "202" extracted from "2025" by _NUMBER_RE's partial match.
        token_span = (m.start(), m.end())
        is_near_year = any(
            abs(token_span[0] - ys) <= 2 or abs(token_span[1] - ye) <= 2
            for ys, ye in year_positions
        )
        if is_near_year and not scale and not unit:
            continue

        # ── Disqualifier 3: no unit evidence for unit-critical fields ──────
        # If the field has specific unit_keywords (e.g. tCO2e, MWh, USD) and
        # neither the token nor the sentence contains any of them, and there
        # is no scale word, the number is likely irrelevant.
        field_needs_unit = len(config.unit_keywords) > 0 and not config.is_percent
        if field_needs_unit and not has_unit_ctx and not scale and not unit:
            continue

        # ── Scoring ────────────────────────────────────────────────────────
        score = 0

        # Base score from token structure
        if scale and unit:
            score += 30
        elif scale:
            score += 20
        elif unit:
            score += 15
        # plain number stays at 0

        # Bonus: unit keyword confirmed anywhere in sentence
        if has_unit_ctx:
            score += 10

        # Bonus: large realistic values preferred
        if val >= 1_000:
            score += 5
        if val >= 1_000_000:
            score += 5

        candidates.append((val, unit, score))

    if not candidates:
        return None, ""

    # Highest score wins; on a tie the largest value wins (more specific data)
    candidates.sort(key=lambda c: (c[2], c[0]), reverse=True)
    best_val, best_unit, _ = candidates[0]
    return best_val, best_unit


def _percent_sanity(value: float) -> Optional[float]:
    """
    Ensure a percent field value is in the plausible range [0, 100].

    ESG reports sometimes write percentages as decimals (0.45 instead of 45%).

    Args:
        value: Raw extracted numeric value.

    Returns:
        Corrected value in [0, 100], or None if implausible.
    """
    if 0.0 <= value <= 1.0:
        return round(value * 100, 4)    # 0.45 → 45.0
    if 0.0 < value <= 100.0:
        return value                    # already correct
    return None                         # e.g. 450% → discard


def _build_attribute(
    value: float,
    unit: str,
    confidence: float,
    context: str,
    config: _FieldConfig,
) -> dict[str, Any]:
    """Construct the standard attribute dict for a successfully extracted field."""
    return {
        "value":      round(value, 4),
        "unit":       unit if unit else config.unit_hint,
        "confidence": round(min(max(confidence, 0.0), 1.0), 3),
        "context":    context[:400].strip(),
    }


def _not_mentioned_attr() -> dict[str, Any]:
    """Return the standard sentinel dict for a field that was not found."""
    return {
        "value":      NOT_MENTIONED,
        "unit":       NOT_MENTIONED,
        "confidence": 0.0,
        "context":    "",
    }

# ---------------------------------------------------------------------------
# Value sanity helpers
# ---------------------------------------------------------------------------

# Year pattern: standalone 4-digit numbers in the range 1900–2100
_YEAR_RE = re.compile(r'(?<!\d)(19\d{2}|20\d{2}|2100)(?!\d)')

# Heading / non-data sentence signals — sentences that are likely labels,
# headings, or narrative text with no real ESG metric value.
_NOISE_PHRASES: frozenset[str] = frozenset({
    "star rating", "vehicle rating", "safety rating", "credit rating",
    "page ", "figure ", "table ", "appendix", "see ", "refer to",
    "as described", "as noted", "as shown", "footnote", "source:",
    "fiscal year", "financial year", "reporting period", "base year",
    "compared to", "versus", "prior year", "previous year",
    "target", "goal", "commitment", "aspiration", "ambition",
    "we aim", "we intend", "we plan", "we seek", "we strive",
    "intern", "trainee", "apprentice", "joining in", "hired in",
})


def _is_year(value: float) -> bool:
    """Return True if value looks like a calendar year (1900–2100)."""
    return 1900.0 <= value <= 2100.0 and value == int(value)


def _is_noise_sentence(sentence: str) -> bool:
    """
    Return True if the sentence is unlikely to contain a real ESG metric.
    Catches headings, ratings, footnotes, forward-looking statements, etc.
    """
    s = sentence.lower()
    return any(phrase in s for phrase in _NOISE_PHRASES)


def _min_value_for_field(config: _FieldConfig) -> float:
    """
    Return the minimum plausible numeric value for a field.

    Rules:
      - Percentage fields  : 0.0  (sanity handled by _percent_sanity)
      - Ratio fields       : 0.5  (CEO pay ratio, injury rate)
      - All others         : 10.0 (filters out 1, 2, 3 … which are never ESG metrics)
    """
    if config.is_percent:
        return 0.0
    if config.unit_hint in ("x (ratio)", "per million hours worked"):
        return 0.5
    return 10.0
# ---------------------------------------------------------------------------
# Per-field extraction logic
# ---------------------------------------------------------------------------

def _extract_field(
    field_name: str,
    sentences: list[str],
    context_window: int = 3,
) -> dict[str, Any]:
    """
    Extract a single ESG field from a pre-split sentence list.

    Algorithm:
      1. Score each sentence for primary (1.0) or secondary (0.6) keyword match.
      2. On a match, search for a number in the same sentence first.
      3. If not found, expand search to ±context_window neighbouring sentences.
      4. Track the highest-confidence result across the whole document.
      5. Apply percent sanity check for percentage fields.

    Confidence rubric:
      same sentence + primary kw + unit keyword  →  ~0.95
      same sentence + primary kw                 →  ~0.85
      same sentence + secondary kw               →  ~0.51
      adjacent sentence + primary kw             →  ~0.60
      window sentence + secondary kw             →  ~0.30–0.45

    Args:
        field_name    : Key in _FIELD_MAP.
        sentences     : Output of _split_sentences().
        context_window: Sentences to search before/after a keyword match.

    Returns:
        Attribute dict from _build_attribute or _not_mentioned_attr.
    """
    config = _FIELD_MAP[field_name]
    best_result: Optional[dict[str, Any]] = None
    best_confidence: float = 0.0

    for i, sentence in enumerate(sentences):
        sent_lower = sentence.lower()

        # Step 1 — keyword scoring
        kw_score: float = 0.0
        for kw in config.primary_keywords:
            if kw.lower() in sent_lower:
                kw_score = 1.0
                break
        if kw_score == 0.0:
            for kw in config.secondary_keywords:
                if kw.lower() in sent_lower:
                    kw_score = 0.6
                    break
        if kw_score == 0.0:
            continue
        
         # ── NEW: skip sentences that are headings, ratings, or forward-looking ──
        if _is_noise_sentence(sentence):
            app_logger.debug(
                f"esg_extractor | {field_name} | noise sentence skipped | {sentence[:80]}"
            )
            continue
        
        # Step 2 — number in same sentence
        val, unit = _best_number_from_text(sentence, config) 

        if val is not None:
            unit_bonus = 0.08 if any(uk in sent_lower for uk in config.unit_keywords) else 0.0
            confidence = kw_score * 0.85 + unit_bonus

            if config.is_percent:
                val = _percent_sanity(val)
                if val is None:
                    continue

            if confidence > best_confidence:
                best_confidence = confidence
                best_result = _build_attribute(val, unit, confidence, sentence, config)

        else:
            # Step 3 — search neighbouring sentences
            lo = max(0, i - context_window)
            hi = min(len(sentences), i + context_window + 1)

            for j in range(lo, hi):
                if j == i:
                    continue
                nearby_val, nearby_unit = _best_number_from_text(sentences[j], config)
                if nearby_val is None:
                    continue

                distance   = abs(j - i)
                confidence = max(kw_score * 0.60 - (distance - 1) * 0.10, 0.20)

                if config.is_percent:
                    nearby_val = _percent_sanity(nearby_val)
                    if nearby_val is None:
                        continue

                if confidence > best_confidence:
                    best_confidence = confidence
                    ctx = f"{sentence} | {sentences[j]}"
                    best_result = _build_attribute(
                        nearby_val, nearby_unit, confidence, ctx, config
                    )
                break  # closest match wins; move to next keyword-matched sentence

    if best_result is None:
        app_logger.debug(f"esg_extractor | {field_name} | Not Mentioned")
        return _not_mentioned_attr()

    app_logger.debug(
        f"esg_extractor | {field_name} | "
        f"value={best_result['value']} confidence={best_result['confidence']}"
    )
    return best_result


# ---------------------------------------------------------------------------
# Summary builder
# ---------------------------------------------------------------------------

def _build_extraction_summary(result: dict[str, Any]) -> dict[str, Any]:
    """
    Compute extraction statistics across all fields.

    Returns:
        {
            "total_fields"       : int,
            "found"              : int,
            "not_mentioned"      : int,
            "avg_confidence"     : float,
            "fields_by_category" : { "E": {"found": int, "total": int}, ... }
        }
    """
    category_stats: dict[str, dict[str, int]] = {}
    found_count = 0
    confidences: list[float] = []

    for fc in _FIELDS:
        attr     = result.get(fc.name, _not_mentioned_attr())
        is_found = attr["value"] != NOT_MENTIONED

        if fc.category not in category_stats:
            category_stats[fc.category] = {"found": 0, "total": 0}
        category_stats[fc.category]["total"] += 1

        if is_found:
            found_count += 1
            category_stats[fc.category]["found"] += 1
            confidences.append(attr["confidence"])

    total    = len(_FIELDS)
    avg_conf = round(sum(confidences) / len(confidences), 3) if confidences else 0.0

    return {
        "total_fields":       total,
        "found":              found_count,
        "not_mentioned":      total - found_count,
        "avg_confidence":     avg_conf,
        "fields_by_category": category_stats,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_esg_attributes(text: str) -> dict[str, Any]:
    """
    Convert raw PDF text into structured ESG attributes.

    Designed to consume pdf_extractor.extract_text() output directly:

        from services.pdf_extractor import extract_text
        from services.esg_extractor import extract_esg_attributes

        raw = extract_text("report.pdf")
        esg = extract_esg_attributes(raw["full_text"])

    Each field in the output:
        {
            "value"     : float | "Not Mentioned",
            "unit"      : str   | "Not Mentioned",
            "confidence": float  (0.0 – 1.0),
            "context"   : str    (source sentence, empty if not found)
        }

    Args:
        text: Concatenated PDF text. May contain \\f page separators.

    Returns:
        Dict with one key per ESG field plus "extraction_summary".

    Raises:
        Never raises — per-field errors are caught, logged, and returned
        as "Not Mentioned".
    """
    if not text or not text.strip():
        app_logger.warning(
            "extract_esg_attributes | empty text received — all fields Not Mentioned"
        )
        result: dict[str, Any] = {fc.name: _not_mentioned_attr() for fc in _FIELDS}
        result["extraction_summary"] = _build_extraction_summary(result)
        return result

    app_logger.info(f"extract_esg_attributes | starting | text_length={len(text)}")

    sentences = _split_sentences(text)
    app_logger.info(f"extract_esg_attributes | sentences={len(sentences)}")

    result = {}
    for field_config in _FIELDS:
        try:
            result[field_config.name] = _extract_field(field_config.name, sentences)
        except Exception as exc:
            app_logger.error(
                f"extract_esg_attributes | field={field_config.name} | error={exc}"
            )
            result[field_config.name] = _not_mentioned_attr()

    result["extraction_summary"] = _build_extraction_summary(result)

    summary = result["extraction_summary"]
    app_logger.info(
        f"extract_esg_attributes | complete | "
        f"found={summary['found']}/{summary['total_fields']} | "
        f"avg_confidence={summary['avg_confidence']}"
    )
    return result   