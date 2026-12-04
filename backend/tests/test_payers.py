"""Tests for payer canonicalization — K3.

The claim this component makes is specific and was the week-1 gate's finding: the four
shared insurers are recoverable from strings that do not match each other textually.
These tests assert exactly that, using the real abbreviations observed in the sampled
files.
"""
from __future__ import annotations

import pytest

from app.payers import (
    SHARED_PAYERS, UnknownPayer, canonicalize, is_non_payer, normalize,
    try_canonicalize,
)


@pytest.mark.parametrize("raw, slug", [
    # Northwestern's abbreviations, which exact matching could not reconcile.
    ("BCBS BCS", "bcbs"),
    ("AET", "aetna"),
    # Advocate and Endeavor write them out.
    ("Blue Cross Blue Shield PPO", "bcbs"),
    ("Aetna Choice POS II", "aetna"),
    ("CIGNA HealthSpring", "cigna"),
    ("UnitedHealthcare Choice Plus", "uhc"),
    ("United Health Care", "uhc"),
    ("UMR", "uhc"),
    ("BCBSIL Blue Advantage HMO", "bcbs"),
    ("HCSC", "bcbs"),
])
def test_known_payers_canonicalize(raw, slug):
    assert canonicalize(raw).slug == slug


def test_all_four_shared_payers_resolve_across_every_spelling():
    """The gate's result, as an assertion.

    Three systems, three different ways of writing the same four insurers. If this
    fails, the price comparison silently loses hospitals.
    """
    spellings = {
        "aetna": ["AET", "Aetna Choice POS II", "AETNA BETTER HEALTH"],
        "bcbs": ["BCBS BCS", "Blue Cross Blue Shield PPO", "BCBSIL"],
        "cigna": ["CIGNA", "Cigna HealthSpring", "CIGNA PPO"],
        "uhc": ["UHC", "UnitedHealthcare Choice Plus", "UNITED HEALTHCARE"],
    }
    for payer in SHARED_PAYERS:
        for raw in spellings[payer.slug]:
            assert canonicalize(raw).slug == payer.slug, raw


def test_bracketed_contract_identifiers_are_stripped():
    """'FIRST HEALTH PLAN [6034]' — the identifier varies by contract."""
    assert normalize("FIRST HEALTH PLAN [6034]") == "FIRST HEALTH PLAN"
    assert canonicalize("FIRST HEALTH PLAN [6034]").slug == "firsthealth"


def test_rental_networks_are_typed_separately():
    """They appear in the payer column but nobody is insured by them."""
    for raw in ["HealthLink PPO", "MultiPlan", "PHCS Network", "The Alliance"]:
        assert canonicalize(raw).payer_type == "rental_network", raw


def test_medicaid_and_medicare_advantage_are_typed():
    assert canonicalize("CountyCare").payer_type == "medicaid"
    assert canonicalize("Essence Healthcare").payer_type == "medicare_advantage"


@pytest.mark.parametrize("raw", [
    "Gross Charge", "gross charge", "Discounted Cash Price", "De-identified minimum",
    "De-identified maximum", "Self Pay", "List Price",
])
def test_non_payer_rate_columns_are_recognised(raw):
    """These are legitimate CMS columns. Treating them as unknown payers would make
    every file fail to load."""
    assert is_non_payer(raw)


def test_an_unknown_payer_raises_rather_than_being_dropped():
    """The central rule: a name nobody recognises stops the load.

    Returning None here would let a snapshot load with rows missing, and a price
    comparison that is quietly missing a hospital is worse than one that fails.
    """
    with pytest.raises(UnknownPayer) as caught:
        canonicalize("Zorblax Mutual Assurance")
    assert "Zorblax" in str(caught.value)
    assert "app/payers.py" in str(caught.value)


def test_blank_payer_raises():
    with pytest.raises(UnknownPayer):
        canonicalize("   ")


def test_try_canonicalize_is_the_non_raising_form():
    assert try_canonicalize("Zorblax Mutual Assurance") is None
    assert try_canonicalize("AET").slug == "aetna"


def test_ordering_specific_before_general():
    """'UnitedHealthcare' must not be caught by a looser pattern first."""
    assert canonicalize("UnitedHealthcare").slug == "uhc"
    assert canonicalize("Blue Cross").slug == "bcbs"
