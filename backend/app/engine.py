"""The cost-share engine — Sprint 2's reasoning layer.

What a hospital publishes is the *negotiated rate*: what the insurer has agreed to pay
for a procedure. That is almost never what the patient pays. The patient pays some
function of that rate and the state of their own benefit plan — how much of the
deductible is left, what the coinsurance percentage is, how close they are to the
out-of-pocket maximum.

This module is that function, and nothing else. It performs no I/O, touches no
database, imports nothing from the rest of the application, and holds no state. That
is deliberate: it is the component the whole product's credibility rests on, so it is
the component that must be exhaustively testable in isolation. Every branch below has
a hand-computed reference case in tests/test_engine.py.

Two design decisions worth recording:

* **Money is Decimal, never float.** 0.2 is not representable in binary floating
  point, so coinsurance arithmetic on floats drifts by fractions of a cent and then
  rounds inconsistently. Decimal with explicit quantization to cents makes the
  arithmetic reproducible and the tests meaningful.

* **The engine shows its work.** Every estimate carries an ordered list of steps with
  the figure each one produced. The product's claim is not "trust this number" but
  "here is how this number was derived" — which means the derivation is a first-class
  output, not debug logging.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

CENTS = Decimal("0.01")
ZERO = Decimal("0")


def money(value: Decimal | int | str) -> Decimal:
    """Quantize to cents, rounding half up — the convention used on a bill.

    Python's default is banker's rounding (ROUND_HALF_EVEN), which rounds 0.125 to
    0.12. Billing rounds it to 0.13. Using the banking default would put the engine
    half a cent away from the explanation printed next to it.
    """
    return Decimal(value).quantize(CENTS, rounding=ROUND_HALF_UP)


class PlanError(ValueError):
    """A plan whose figures cannot describe a real benefit design."""


@dataclass(frozen=True)
class Plan:
    """The user's benefit design and how much of it they have already used.

    All figures are per-year and per-person, which is the simplification the MVP
    declares: family deductibles, separate in- and out-of-network accumulators, and
    per-admission caps are out of scope and are stated as limitations in the paper.
    """

    name: str
    deductible: Decimal
    deductible_met: Decimal
    coinsurance_rate: Decimal          # 0.20 means the patient pays 20% after deductible
    oop_max: Decimal
    oop_met: Decimal
    copay: Decimal | None = None       # set for copay-only services; overrides the above

    def __post_init__(self) -> None:
        for label, value in (
            ("deductible", self.deductible),
            ("deductible_met", self.deductible_met),
            ("oop_max", self.oop_max),
            ("oop_met", self.oop_met),
        ):
            if value < ZERO:
                raise PlanError(f"{label} cannot be negative.")

        if not (ZERO <= self.coinsurance_rate <= Decimal("1")):
            raise PlanError("coinsurance_rate must be between 0 and 1.")

        if self.copay is not None and self.copay < ZERO:
            raise PlanError("copay cannot be negative.")

        # Having met more than the whole deductible is not an error in the wild —
        # accumulators are reported inconsistently — but it is not meaningful either,
        # so it is clamped at use rather than rejected here. The out-of-pocket maximum
        # is different: a maximum below what has already been paid is incoherent, and
        # silently accepting it would produce a negative remaining cap.
        if self.oop_met > self.oop_max:
            raise PlanError(
                "oop_met cannot exceed oop_max — check the figures entered."
            )

    @property
    def remaining_deductible(self) -> Decimal:
        return max(ZERO, self.deductible - self.deductible_met)

    @property
    def remaining_oop(self) -> Decimal:
        return max(ZERO, self.oop_max - self.oop_met)


@dataclass(frozen=True)
class Step:
    """One line of the derivation, as it will be shown to the user."""

    label: str
    detail: str
    amount: Decimal


@dataclass(frozen=True)
class Estimate:
    low: Decimal
    high: Decimal
    steps: list[Step] = field(default_factory=list)

    @property
    def is_single_value(self) -> bool:
        return self.low == self.high


def patient_responsibility(rate: Decimal, plan: Plan) -> tuple[Decimal, list[Step]]:
    """What the patient owes for one negotiated rate, with the arithmetic.

    The order of operations is the order a claim is actually adjudicated:

      1. the deductible absorbs the charge first, up to whatever is left of it;
      2. coinsurance applies only to the part above the deductible;
      3. the out-of-pocket maximum caps the total, however the first two came out.

    Step 3 is the one that is easy to get wrong, and the one that matters most to a
    patient who is already deep into a bad year: once the cap is reached, the marginal
    cost of care is zero, and an estimator that does not model that will overstate the
    bill by thousands.
    """
    if rate < ZERO:
        raise ValueError("A negotiated rate cannot be negative.")

    rate = money(rate)
    steps: list[Step] = [
        Step("Negotiated rate",
             f"What {plan.name} has agreed to pay this hospital for this procedure.",
             rate)
    ]

    # --- copay-only services ------------------------------------------------------
    # Some plans settle a service with a flat copay and no deductible or coinsurance.
    # The out-of-pocket maximum still caps it, so the cap is applied below rather than
    # returning early here.
    if plan.copay is not None:
        before_cap = money(min(plan.copay, rate))
        steps.append(Step(
            "Flat copay",
            f"This plan charges a flat ${money(plan.copay)} copay for this service"
            + (" (capped at the negotiated rate)." if plan.copay > rate else "."),
            before_cap,
        ))
    else:
        # --- deductible -----------------------------------------------------------
        toward_deductible = money(min(rate, plan.remaining_deductible))
        if plan.remaining_deductible <= ZERO:
            steps.append(Step(
                "Deductible",
                f"Already met — ${money(plan.deductible_met)} of "
                f"${money(plan.deductible)} paid this year, so none of this charge "
                "goes toward it.",
                ZERO,
            ))
        else:
            steps.append(Step(
                "Deductible",
                f"${money(plan.remaining_deductible)} of the "
                f"${money(plan.deductible)} deductible is unmet, so "
                f"${toward_deductible} of this charge is paid in full by you.",
                toward_deductible,
            ))

        # --- coinsurance ----------------------------------------------------------
        after_deductible = money(rate - toward_deductible)
        coinsurance = money(after_deductible * plan.coinsurance_rate)
        # format(..., 'f') rather than str(): Decimal.normalize() turns 20 into
        # Decimal('2E+1'), and str() of that is "2E+1". It reached a user-facing
        # string — "2E+1% of the remaining $800.00" — before anyone noticed, because
        # the tests asserted the amounts and not the prose around them.
        percent = format((plan.coinsurance_rate * 100).normalize(), "f")
        steps.append(Step(
            "Coinsurance",
            f"{percent}% of the remaining ${after_deductible}."
            if after_deductible > ZERO
            else "Nothing remains above the deductible, so no coinsurance applies.",
            coinsurance,
        ))

        before_cap = money(toward_deductible + coinsurance)
        steps.append(Step(
            "Subtotal",
            "Deductible portion plus coinsurance, before the out-of-pocket maximum.",
            before_cap,
        ))

    # --- out-of-pocket maximum --------------------------------------------------
    remaining_oop = plan.remaining_oop
    owed = money(min(before_cap, remaining_oop))

    if owed < before_cap:
        steps.append(Step(
            "Out-of-pocket maximum",
            f"Only ${money(remaining_oop)} of the ${money(plan.oop_max)} "
            "out-of-pocket maximum is left, which caps what you can be charged. "
            "Your plan pays the rest.",
            owed,
        ))
    else:
        steps.append(Step(
            "Out-of-pocket maximum",
            f"${money(remaining_oop)} of the ${money(plan.oop_max)} maximum "
            "remains, so the cap does not change this estimate.",
            owed,
        ))

    steps.append(Step("Your estimated cost", "What you would owe for this procedure.", owed))
    return owed, steps


def estimate(rate_low: Decimal, rate_high: Decimal, plan: Plan) -> Estimate:
    """Turn a range of negotiated rates into a range of patient costs.

    The range is not a confidence interval and is not invented. It is the spread of
    the rates actually published for this procedure, at this hospital, for this
    insurer, across that insurer's plan variants — which in the real files is often
    wide. Presenting the midpoint alone would imply a precision the source data does
    not have.

    Because `patient_responsibility` is monotonic non-decreasing in the rate (proved
    by property test, not assumed), the low rate produces the low cost and the high
    rate the high cost; no search is needed.
    """
    if rate_low > rate_high:
        raise ValueError("rate_low cannot exceed rate_high.")

    low, steps = patient_responsibility(rate_low, plan)
    high, high_steps = patient_responsibility(rate_high, plan)

    # The steps shown are those of the upper bound: when a range is presented, the
    # figure a patient needs explained is the one they might actually be billed.
    return Estimate(low=low, high=high, steps=high_steps if high != low else steps)
