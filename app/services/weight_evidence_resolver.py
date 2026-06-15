# -*- coding: utf-8 -*-
"""Weight evidence resolver for automated weight decision from multiple candidates."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WeightCandidate:
    """A single weight evidence candidate."""

    value: float
    unit: str
    confidence: float
    source_type: str
    source_note: str
    source_image: str
    reject_codes: list[str] = field(default_factory=list)


@dataclass
class WeightResolution:
    """Result of weight evidence resolution."""

    resolved_weight_g: float | None
    decision: str  # "auto_resolved" or "needs_review"
    reason: str
    candidates_used: list[dict[str, Any]] = field(default_factory=list)
    rejected_candidates: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# Net weight keywords in Chinese and English
NET_WEIGHT_KEYWORDS = [
    "净重",
    "net weight",
    "netweight",
    "net-weight",
    "nw.",
    "nw:",
]

# Gross weight keywords
GROSS_WEIGHT_KEYWORDS = [
    "毛重",
    "gross weight",
    "grossweight",
    "gross-weight",
    "gw.",
    "gw:",
]


def _is_net_weight_source(source_note: str) -> bool:
    """Check if source note indicates net weight.

    Allows Chinese keywords (净重) at the start without requiring trailing weight indicator.
    For English keywords, requires the keyword to be at start or followed by weight indicators.
    """
    note_lower = source_note.lower()

    # Check if it contains net weight keywords
    has_net_weight = any(kw in note_lower for kw in NET_WEIGHT_KEYWORDS)

    if not has_net_weight:
        return False

    # For English keywords, check if it's in a weight context
    english_keywords = ["net weight", "netweight", "net-weight", "nw.", "nw:"]
    has_english_kw = any(kw in note_lower for kw in english_keywords)

    if has_english_kw:
        # Check that English keyword is followed by weight indicator or at word boundary
        for kw in english_keywords:
            pos = note_lower.find(kw)
            if pos != -1:
                after_kw = note_lower[pos + len(kw):].lstrip()
                if not after_kw:
                    return True
                if after_kw[0] in ':=,':
                    return True
                if after_kw and after_kw[0].isdigit():
                    return True
                # Only accept actual weight units (g, kg, ml, oz, lb)
                weight_units = ('g ', 'kg', 'ml ', 'oz ', 'lb ', 'gram')
                if any(after_kw.startswith(unit) for unit in weight_units):
                    return True
        # If only English keyword found but not in weight context, reject
        return False

    # For Chinese keywords (净重), accept if present at all
    # These are universally used for weight in product listings
    if "净重" in source_note:
        return True

    return False


def _extract_net_weight_from_note(source_note: str, value: float) -> tuple[float, bool]:
    """
    Extract net weight from source note.

    Returns (net_weight_g, is_net_weight).
    """
    note_lower = source_note.lower()

    # Pattern: "净重/毛重 650g/790g" or "净重:650g" or "净重=650g"
    # If the source_note explicitly states the value is net weight, use it

    if "净重" in source_note:
        # Chinese format: 净重/毛重 650g/790g
        # The first value is net weight
        return value, True

    if "net weight" in note_lower or "netweight" in note_lower:
        return value, True

    return value, False


def _is_outlier(value: float, reference_values: list[float], threshold_ratio: float = 2.0) -> bool:
    """Check if value is an outlier compared to reference values.

    An outlier is a value that differs by more than threshold_ratio from ALL reference values.
    For example, if threshold_ratio=2.0, a value is an outlier if it's >2x the max or <0.5x the min.
    """
    if not reference_values:
        return False

    min_ref = min(reference_values)
    max_ref = max(reference_values)

    # If value is more than threshold times the max reference, it's an outlier
    if value > max_ref * threshold_ratio:
        return True

    # If value is less than min reference / threshold, it's also an outlier
    if value < min_ref / threshold_ratio:
        return True

    return False


def resolve_weight_evidence(candidates: list[dict[str, Any]]) -> WeightResolution:
    """
    Resolve weight evidence from multiple candidates.

    Rules:
    1. Remove outliers first (values more than 2x from median of all values)
    2. Filter remaining candidates by confidence >= 0.85 and net weight indication
    3. If remaining candidates differ by <= 5% or <= 30g, auto-resolve to max
    4. Otherwise, return needs_review

    Args:
        candidates: List of weight evidence candidates

    Returns:
        WeightResolution with decision and resolved weight
    """
    if not candidates:
        return WeightResolution(
            resolved_weight_g=None,
            decision="needs_review",
            reason="no_candidates",
        )

    # Step 1: Remove outliers first (before quality filtering)
    # This ensures we don't let obviously wrong values block valid ones
    outlier_warnings = []
    outlier_candidates = []  # Track outliers for rejected list
    was_outlier_removed = False
    values = [float(c.get("value", 0)) for c in candidates if float(c.get("value", 0)) > 0]

    if len(values) >= 3:
        median_value = sorted(values)[len(values) // 2]
        non_outlier_values = [v for v in values if not _is_outlier(v, [median_value])]
        outlier_values = [v for v in values if v not in non_outlier_values]

        if outlier_values:
            was_outlier_removed = True
            outlier_warnings = ["outlier_excluded"]
            for v in outlier_values:
                outlier_warnings.append(f"outlier_excluded_{int(v)}g")
            # Track outlier candidates
            outlier_candidates = [c for c in candidates if float(c.get("value", 0)) in outlier_values]
            # Keep only non-outlier candidates
            candidates = [c for c in candidates if float(c.get("value", 0)) in non_outlier_values]
            values = non_outlier_values

    # Step 2: Filter by confidence and net weight indication
    valid_candidates = []
    rejected_candidates = list(outlier_candidates)  # Start with outlier candidates as rejected

    for candidate in candidates:
        value = float(candidate.get("value", 0))
        confidence = float(candidate.get("confidence", 0))
        source_note = candidate.get("source_note", "")
        source_type = candidate.get("source_type", "")
        reject_codes = candidate.get("reject_codes", [])

        # Skip zero or negative values
        if value <= 0:
            rejected_candidates.append(candidate)
            continue

        # Check confidence threshold - must meet minimum
        if confidence < 0.85:
            rejected_candidates.append(candidate)
            continue

        # Check if this is a net weight source
        is_net_weight = _is_net_weight_source(source_note)
        if not is_net_weight:
            rejected_candidates.append(candidate)
            continue

        valid_candidates.append(candidate)

    # If we started with multiple candidates but only some passed filter,
    # it's a mixed batch - need review to investigate the failed ones
    # BUT: If outliers were removed, we already handled the "bad" candidate - skip this check
    if not was_outlier_removed and len(candidates) > 1 and len(valid_candidates) > 0 and len(rejected_candidates) > 0:
        # Determine why some were rejected
        confidence_failed = any(float(c.get("confidence", 0)) < 0.85 for c in rejected_candidates)
        net_weight_failed = any(not _is_net_weight_source(c.get("source_note", "")) for c in rejected_candidates)

        if confidence_failed and len(valid_candidates) >= 1:
            return WeightResolution(
                resolved_weight_g=None,
                decision="needs_review",
                reason="mixed_confidence_in_batch",
                candidates_used=valid_candidates,
                rejected_candidates=rejected_candidates,
            )
        if net_weight_failed and len(valid_candidates) >= 1:
            return WeightResolution(
                resolved_weight_g=None,
                decision="needs_review",
                reason="mixed_net_weight_in_batch",
                candidates_used=valid_candidates,
                rejected_candidates=rejected_candidates,
            )

    if not valid_candidates:
        return WeightResolution(
            resolved_weight_g=None,
            decision="needs_review",
            reason="no_net_weight_candidates",
            rejected_candidates=rejected_candidates,
        )

    # Extract values from valid candidates
    values = [float(c.get("value", 0)) for c in valid_candidates]

    # Check for consensus among remaining candidates
    if len(values) == 1:
        # Single valid candidate - auto resolve
        warnings = list(outlier_warnings) if outlier_warnings else []
        if len(candidates) > 1:
            warnings.append("single_valid_candidate")

        return WeightResolution(
            resolved_weight_g=values[0],
            decision="auto_resolved",
            reason="single_valid_candidate",
            candidates_used=valid_candidates,
            rejected_candidates=rejected_candidates,
            warnings=warnings,
        )

    min_val = min(values)
    max_val = max(values)

    # Calculate percentage difference
    if min_val > 0:
        pct_diff = (max_val - min_val) / min_val * 100
    else:
        pct_diff = float("inf")

    abs_diff = max_val - min_val

    # If difference is within tolerance (5% or 30g), auto-resolve to max
    if pct_diff <= 5.0 or abs_diff <= 30:
        warnings = list(outlier_warnings) if outlier_warnings else []
        if abs_diff > 0:
            warnings.append(f"minor_weight_conflict_{int(min_val)}g_to_{int(max_val)}g")

        return WeightResolution(
            resolved_weight_g=max_val,  # Take max to avoid underestimating shipping weight
            decision="auto_resolved",
            reason="minor_net_weight_conflict_take_max",
            candidates_used=valid_candidates,
            rejected_candidates=rejected_candidates,
            warnings=warnings,
        )

    # Major conflict - needs review
    return WeightResolution(
        resolved_weight_g=None,
        decision="needs_review",
        reason=f"major_net_weight_conflict_range_{int(min_val)}g_to_{int(max_val)}g",
        candidates_used=valid_candidates,
        rejected_candidates=rejected_candidates,
        warnings=[f"weight_range_too_large_{int(pct_diff)}pct_diff"] + outlier_warnings if outlier_warnings else [],
    )