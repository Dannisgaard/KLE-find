"""CPR detection and policy. Security-critical.

The rule: no text leaves the system without passing through approve_text().
The LLM layer only accepts ApprovedText (see services/llm/base.py), so this
module is the single gate.

Detection is deliberately broad. Modulus 11 is not used to discard matches,
because the check digit was dropped for numbers issued from 2007 onward.
Discarding on modulus 11 would let exactly the newest numbers through. A false
positive is far less harmful than a leaked CPR number.
"""

import re
from dataclasses import dataclass

from app.core.config import CprPolicy
from app.core.exceptions import CprFoundError
from app.services.llm.base import _APPROVAL_KEY, ApprovedText

# Six digits (DDMMYY), an optional hyphen or space, four digits.
# The lookarounds ensure the match is not part of a longer digit sequence.
_CPR_PATTERN = re.compile(r"(?<!\d)(\d{6})[- ]?(\d{4})(?!\d)")

_DAYS_IN_MONTH = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
_MODULUS_11_WEIGHTS = (4, 3, 2, 7, 6, 5, 4, 3, 2, 1)
_MASK = "XXXXXX-XXXX"


@dataclass(frozen=True)
class CprFinding:
    """Location of a possible CPR number. The number itself is never stored."""

    start: int
    length: int
    # Only an extra signal. Never used to discard a finding.
    modulus_11_ok: bool


def find_cpr(text: str) -> list[CprFinding]:
    """Finds possible CPR numbers in the text."""
    findings: list[CprFinding] = []
    for match in _CPR_PATTERN.finditer(text):
        digits = match.group(1) + match.group(2)
        if not _is_plausible_date(digits[:6]):
            continue
        findings.append(
            CprFinding(
                start=match.start(),
                length=match.end() - match.start(),
                modulus_11_ok=_passes_modulus_11(digits),
            )
        )
    return findings


def approve_text(text: str, policy: CprPolicy) -> ApprovedText:
    """Runs the CPR check and returns text that may be sent to an LLM.

    REJECT: raises CprFoundError with count and positions. The numbers are never included.
    MASK: replaces the numbers with a mask and returns the rest.
    """
    findings = find_cpr(text)
    if findings:
        if policy is CprPolicy.REJECT:
            raise CprFoundError(
                finding_count=len(findings),
                positions=[(f.start, f.length) for f in findings],
            )
        text = _mask(text, findings)
    return ApprovedText(text, key=_APPROVAL_KEY)


def _is_plausible_date(ddmmyy: str) -> bool:
    """Checks format and date. Day + 60 is accepted, because replacement numbers use it."""
    day = int(ddmmyy[0:2])
    month = int(ddmmyy[2:4])
    if day > 60:
        day -= 60
    if not 1 <= month <= 12:
        return False
    return 1 <= day <= _DAYS_IN_MONTH[month]


def _passes_modulus_11(digits: str) -> bool:
    total = sum(int(d) * w for d, w in zip(digits, _MODULUS_11_WEIGHTS, strict=False))
    return total % 11 == 0


def _mask(text: str, findings: list[CprFinding]) -> str:
    # Replace from the end, so the earlier positions stay valid.
    for finding in reversed(findings):
        text = text[: finding.start] + _MASK + text[finding.start + finding.length :]
    return text
