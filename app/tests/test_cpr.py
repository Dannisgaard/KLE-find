"""CPR protection. All numbers are made up. No real CPR numbers belong in the tests."""

import pytest

from app.core.config import CprPolicy
from app.core.exceptions import CprFoundError
from app.services.cpr import approve_text, find_cpr
from app.services.llm.base import ApprovedText

# Made-up number: 1 January 1970, with suffix 1234. It fails modulus 11.
FAKE_CPR = "010170-1234"


@pytest.mark.parametrize("text", ["010170-1234", "0101701234", "010170 1234"])
def test_finds_both_formats(text: str) -> None:
    assert len(find_cpr(f"Borger {text} er omfattet")) == 1


@pytest.mark.parametrize("text", ["320199-1234", "001199-1234", "001399-1234", "310299-1234"])
def test_rejects_invalid_dates(text: str) -> None:
    assert find_cpr(text) == []


def test_accepts_day_raised_by_60_for_replacement_numbers() -> None:
    assert len(find_cpr("610170-1234")) == 1


def test_finds_numbers_that_fail_modulus_11() -> None:
    findings = find_cpr(FAKE_CPR)

    assert len(findings) == 1
    assert findings[0].modulus_11_ok is False


def test_ignores_digit_sequences_that_are_longer() -> None:
    assert find_cpr("12010170123456") == []


def test_finding_does_not_expose_the_number() -> None:
    finding = find_cpr(f"x {FAKE_CPR}")[0]

    assert "0101" not in repr(finding)
    assert "1234" not in repr(finding)


def test_reject_raises_with_count_and_positions_only() -> None:
    with pytest.raises(CprFoundError) as info:
        approve_text(f"Sag vedr. {FAKE_CPR}", CprPolicy.REJECT)

    error = info.value
    assert error.status_code == 422
    assert error.finding_count == 1
    assert error.positions == [(10, 11)]
    assert "010170" not in str(error)
    assert "1234" not in str(error)


def test_mask_replaces_the_number() -> None:
    approved = approve_text(f"Sag vedr. {FAKE_CPR} og andet", CprPolicy.MASK)

    assert approved.text == "Sag vedr. XXXXXX-XXXX og andet"
    assert find_cpr(approved.text) == []


def test_clean_text_is_approved_unchanged() -> None:
    approved = approve_text("Ansøgning om tilladelse til carport", CprPolicy.REJECT)

    assert approved.text == "Ansøgning om tilladelse til carport"


def test_approved_text_cannot_be_built_around_the_check() -> None:
    with pytest.raises(TypeError):
        ApprovedText("Ansøgning om tilladelse", key=object())


def test_approved_text_repr_hides_content() -> None:
    approved = approve_text("hemmelig tekst", CprPolicy.REJECT)

    assert "hemmelig" not in repr(approved)
