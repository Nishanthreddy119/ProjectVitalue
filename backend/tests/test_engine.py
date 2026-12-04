"""Tests for the cost-share engine.

Two kinds, doing two different jobs.

**Reference cases** fix the arithmetic against figures computed by hand, away from the
code. Each one is written out in its docstring so a reader can check the expected
number without running anything. If the engine is ever refactored, these catch a
changed answer.

**Properties** assert the invariants that must hold for *every* input, not just the
ones someone thought to write down. Hypothesis generates thousands of plans and rates
looking for a counterexample. The reference cases prove the engine is right about the
cases we imagined; the properties look for the ones we did not.
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from app.engine import Estimate, Plan, PlanError, Step, estimate, money, patient_responsibility


def D(value: str | int) -> Decimal:
    return Decimal(str(value))


def plan(**overrides) -> Plan:
    """A standard plan, with the one field under test overridden."""
    base = dict(
        name="Test PPO",
        deductible=D(2000),
        deductible_met=D(0),
        coinsurance_rate=D("0.20"),
        oop_max=D(6000),
        oop_met=D(0),
    )
    base.update(overrides)
    return Plan(**base)


def owed(rate, **overrides) -> Decimal:
    amount, _ = patient_responsibility(D(rate), plan(**overrides))
    return amount


# ----------------------------------------------------------- reference cases ----

def test_deductible_entirely_unmet():
    """Rate 1200, nothing paid yet toward a 2000 deductible.

    The whole charge falls inside the deductible, so the patient pays all of it and
    no coinsurance applies: 1200.
    """
    assert owed(1200) == D("1200.00")


def test_deductible_partially_met():
    """Rate 1200, 1500 of the 2000 deductible already paid.

    500 is left of the deductible, so 500 of the charge is paid in full.
    The remaining 700 attracts 20% coinsurance = 140.
    Total: 500 + 140 = 640.
    """
    assert owed(1200, deductible_met=D(1500)) == D("640.00")


def test_deductible_fully_met():
    """Rate 1200, deductible fully met. Only coinsurance: 20% of 1200 = 240."""
    assert owed(1200, deductible_met=D(2000)) == D("240.00")


def test_deductible_met_beyond_the_deductible_is_clamped():
    """An accumulator reporting more than the deductible must not create a credit."""
    assert owed(1200, deductible_met=D(9999)) == D("240.00")


def test_out_of_pocket_maximum_caps_the_charge():
    """Rate 1200, 1500 of deductible met, but only 200 of the OOP maximum remains.

    The arithmetic would produce 640 (see above), but the patient cannot be charged
    more than the 200 left before the cap. Answer: 200.
    """
    assert owed(1200, deductible_met=D(1500), oop_met=D(5800)) == D("200.00")


def test_out_of_pocket_maximum_already_reached():
    """Once the maximum is reached the marginal cost of care is zero."""
    assert owed(1200, oop_met=D(6000)) == D("0.00")


def test_copay_only_service():
    """A flat copay ignores the deductible and coinsurance entirely."""
    assert owed(1200, copay=D(75), deductible_met=D(0)) == D("75.00")


def test_copay_is_capped_at_the_negotiated_rate():
    """A copay larger than the rate cannot make the patient pay more than the rate."""
    assert owed(90, copay=D(150)) == D("90.00")


def test_copay_is_still_capped_by_the_out_of_pocket_maximum():
    assert owed(1200, copay=D(75), oop_met=D(5950)) == D("50.00")


def test_zero_coinsurance_charges_only_the_deductible_portion():
    assert owed(1200, deductible_met=D(1500), coinsurance_rate=D(0)) == D("500.00")


def test_full_coinsurance_charges_the_whole_rate():
    assert owed(1200, deductible_met=D(2000), coinsurance_rate=D(1)) == D("1200.00")


def test_zero_rate_costs_nothing():
    assert owed(0) == D("0.00")


def test_rounding_is_half_up_not_bankers():
    """20% of 1,000.25 is 200.05 exactly; 20% of 62.55 is 12.51 under half-up.

    Python's default rounding would give 12.50 here. A bill would say 12.51.
    """
    assert owed("62.55", deductible_met=D(2000)) == D("12.51")


# ------------------------------------------------------------- the steps -------

def test_steps_are_ordered_and_end_with_the_answer():
    amount, steps = patient_responsibility(D(1200), plan(deductible_met=D(1500)))
    labels = [s.label for s in steps]
    assert labels == [
        "Negotiated rate",
        "Deductible",
        "Coinsurance",
        "Subtotal",
        "Out-of-pocket maximum",
        "Your estimated cost",
    ]
    assert steps[-1].amount == amount
    assert all(isinstance(s, Step) and s.detail for s in steps)


def test_steps_show_the_deductible_and_coinsurance_split():
    _, steps = patient_responsibility(D(1200), plan(deductible_met=D(1500)))
    by_label = {s.label: s.amount for s in steps}
    assert by_label["Deductible"] == D("500.00")
    assert by_label["Coinsurance"] == D("140.00")


def test_steps_explain_the_cap_when_it_binds():
    _, steps = patient_responsibility(
        D(1200), plan(deductible_met=D(1500), oop_met=D(5800))
    )
    cap = next(s for s in steps if s.label == "Out-of-pocket maximum")
    assert "caps what you can be charged" in cap.detail


def test_copay_path_has_no_coinsurance_step():
    _, steps = patient_responsibility(D(1200), plan(copay=D(75)))
    assert [s.label for s in steps] == [
        "Negotiated rate", "Flat copay", "Out-of-pocket maximum", "Your estimated cost"
    ]


# ------------------------------------------------------------- validation ------

@pytest.mark.parametrize("bad", [
    {"deductible": D(-1)},
    {"deductible_met": D(-1)},
    {"oop_max": D(-1)},
    {"oop_met": D(-1)},
    {"coinsurance_rate": D("1.5")},
    {"coinsurance_rate": D("-0.1")},
    {"copay": D(-5)},
    {"oop_met": D(9000)},          # more paid than the maximum allows
])
def test_incoherent_plans_are_rejected(bad):
    with pytest.raises(PlanError):
        plan(**bad)


def test_negative_rate_is_rejected():
    with pytest.raises(ValueError):
        patient_responsibility(D(-1), plan())


def test_inverted_range_is_rejected():
    with pytest.raises(ValueError):
        estimate(D(500), D(100), plan())


# -------------------------------------------------------------- the range ------

def test_range_uses_low_and_high_rates():
    result = estimate(D(1000), D(2000), plan(deductible_met=D(2000)))
    assert result.low == D("200.00")
    assert result.high == D("400.00")
    assert not result.is_single_value


def test_identical_rates_collapse_to_one_value():
    result = estimate(D(1000), D(1000), plan())
    assert result.is_single_value
    assert result.low == result.high


# ------------------------------------------------------------- properties -----
# Hypothesis searches for inputs that break these. They are the claims the paper
# makes about the engine, stated as executable assertions.

cash = st.decimals(min_value=0, max_value=100_000, places=2, allow_nan=False,
                   allow_infinity=False)
rates = st.decimals(min_value=0, max_value=250_000, places=2, allow_nan=False,
                    allow_infinity=False)
coinsurance = st.decimals(min_value=0, max_value=1, places=2)


@st.composite
def plans(draw) -> Plan:
    oop_max = draw(cash)
    oop_met = draw(st.decimals(min_value=0, max_value=oop_max, places=2))
    return Plan(
        name="Generated",
        deductible=draw(cash),
        deductible_met=draw(cash),
        coinsurance_rate=draw(coinsurance),
        oop_max=oop_max,
        oop_met=oop_met,
        copay=draw(st.one_of(st.none(), cash)),
    )


@given(rate=rates, p=plans())
@settings(max_examples=400, deadline=None)
def test_property_estimate_is_never_negative(rate, p):
    amount, _ = patient_responsibility(rate, p)
    assert amount >= 0


@given(rate=rates, p=plans())
@settings(max_examples=400, deadline=None)
def test_property_estimate_never_exceeds_the_negotiated_rate(rate, p):
    """A patient can never owe more than the price the insurer negotiated."""
    amount, _ = patient_responsibility(rate, p)
    assert amount <= money(rate)


@given(rate=rates, p=plans())
@settings(max_examples=400, deadline=None)
def test_property_estimate_never_exceeds_remaining_out_of_pocket(rate, p):
    """The cap is absolute: no combination of inputs may breach it."""
    amount, _ = patient_responsibility(rate, p)
    assert amount <= p.remaining_oop


@given(low=rates, delta=rates, p=plans())
@settings(max_examples=400, deadline=None)
def test_property_monotonic_in_the_rate(low, delta, p):
    """A higher negotiated rate can never produce a lower patient cost.

    `estimate` relies on this to map the low rate to the low cost without searching.
    """
    high = low + delta
    assume(high <= Decimal(250_000))
    a, _ = patient_responsibility(low, p)
    b, _ = patient_responsibility(high, p)
    assert a <= b


@given(low=rates, delta=rates, p=plans())
@settings(max_examples=200, deadline=None)
def test_property_range_is_ordered_and_bounded(low, delta, p):
    high = low + delta
    assume(high <= Decimal(250_000))
    result = estimate(low, high, p)
    assert isinstance(result, Estimate)
    assert result.low <= result.high
    assert result.high <= p.remaining_oop


@given(rate=rates, p=plans())
@settings(max_examples=200, deadline=None)
def test_property_final_step_equals_the_returned_amount(rate, p):
    """The explanation can never disagree with the number it explains."""
    amount, steps = patient_responsibility(rate, p)
    assert steps[-1].amount == amount


def test_coinsurance_percentage_is_written_as_a_number_not_scientific_notation():
    """Decimal('0.20') * 100 normalizes to Decimal('2E+1'), whose str() is '2E+1'.

    That string reached the explanation shown to the user — "2E+1% of the remaining
    $800.00" — because every earlier test asserted the amounts and none asserted the
    prose. This one asserts the prose.
    """
    for rate, expected in [("0.20", "20%"), ("0.1", "10%"), ("0.125", "12.5%"),
                           ("0.05", "5%"), ("1", "100%")]:
        _, steps = patient_responsibility(
            D(1000), plan(coinsurance_rate=D(rate), deductible_met=D(2000))
        )
        detail = next(s for s in steps if s.label == "Coinsurance").detail
        assert expected in detail, (rate, detail)
        assert "E+" not in detail
