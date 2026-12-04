"""Catalogue and estimate endpoints — Sprint 2's API surface.

Four routes:

    GET  /procedures   what can be priced
    GET  /hospitals    where, with the source file each hospital's rates came from
    GET  /payers       which insurers appear in the snapshot
    GET  /plans        the preset benefit designs offered on the plan screen
    POST /estimate     the one that matters

`POST /estimate` returns a range, the arithmetic that produced it, and a citation to
the published file the rate came from. The citation is not decoration: the product's
claim is that its numbers are traceable, and an estimate the user cannot trace back to
a source is indistinguishable from one the application invented.

These routes are deliberately unauthenticated. Price data is public by law, the
snapshot contains no personal information, and the plan figures a user enters are
accepted in the request and never stored. Requiring a token here would add a login
wall in front of public information without protecting anything.
"""
from __future__ import annotations

import sqlite3
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from . import catalogue, db
from .engine import Plan, PlanError, estimate as compute_estimate, money

router = APIRouter(tags=["catalogue"])

DISCLAIMER = (
    "An estimate based on prices this hospital published and the plan details you "
    "entered. It is not a bill, not a quote, and not a guarantee of price. Confirm "
    "with your provider and insurer before treatment."
)


# ------------------------------------------------------------------ schemas ----

class PlanInput(BaseModel):
    """Either a preset by slug, or explicit figures. Explicit figures win."""

    preset: str | None = Field(default=None, description="Slug from GET /plans")
    deductible: Decimal | None = None
    deductible_met: Decimal | None = None
    coinsurance_rate: Decimal | None = Field(
        default=None, description="0.2 for 20%. Percentages above 1 are rejected."
    )
    oop_max: Decimal | None = None
    oop_met: Decimal | None = None
    copay: Decimal | None = None

    @field_validator("coinsurance_rate")
    @classmethod
    def _rate_is_a_fraction(cls, value: Decimal | None) -> Decimal | None:
        # A user typing "20" means 20%, and silently treating it as 2000% would
        # produce a confidently wrong number. Reject it and say so.
        if value is not None and value > 1:
            raise ValueError(
                "coinsurance_rate is a fraction: use 0.2 for 20%, not 20."
            )
        return value


class EstimateRequest(BaseModel):
    procedure_code: str = Field(min_length=3, max_length=10)
    payer_slug: str = Field(min_length=2, max_length=40)
    hospital_slug: str | None = Field(
        default=None,
        description="Omit to price the procedure at every hospital that publishes it.",
    )
    plan: PlanInput


class StepOut(BaseModel):
    label: str
    detail: str
    amount: Decimal


class SourceOut(BaseModel):
    file: str
    url: str
    retrieved_on: str
    plan_count: int
    note: str


class HospitalEstimate(BaseModel):
    hospital_slug: str
    hospital_name: str
    health_system: str
    city: str
    rate_low: Decimal
    rate_high: Decimal
    estimate_low: Decimal
    estimate_high: Decimal
    steps: list[StepOut]
    source: SourceOut


class EstimateResponse(BaseModel):
    procedure_code: str
    procedure_name: str
    plain_name: str
    payer_name: str
    plan_name: str
    results: list[HospitalEstimate]
    cheapest_hospital_slug: str | None
    disclaimer: str = DISCLAIMER


# ------------------------------------------------------------ plan assembly ----

def _build_plan(conn: sqlite3.Connection, supplied: PlanInput) -> Plan:
    """Turn the request's plan block into an engine Plan.

    A preset supplies the benefit design; the user always supplies how much they have
    already paid, because no preset can know that. Any explicit figure overrides the
    preset, so "the standard PPO but my deductible is 2,500" is expressible.
    """
    base: dict[str, Decimal | None] = {}
    name = "Your plan"

    if supplied.preset:
        row = conn.execute(
            "SELECT * FROM plans WHERE slug = ?", (supplied.preset,)
        ).fetchone()
        if row is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"No preset plan {supplied.preset!r}. See GET /plans.",
            )
        name = row["name"]
        try:
            base = {
                "deductible": Decimal(row["deductible"]),
                "coinsurance_rate": Decimal(row["coinsurance_rate"]),
                "oop_max": Decimal(row["oop_max"]),
                "copay": Decimal(row["copay"]) if row["copay"] is not None else None,
            }
        except InvalidOperation as exc:                        # pragma: no cover
            raise HTTPException(500, "A preset plan holds a malformed figure.") from exc

    def pick(field: str, fallback: Decimal) -> Decimal:
        explicit = getattr(supplied, field)
        if explicit is not None:
            return Decimal(explicit)
        stored = base.get(field)
        return Decimal(stored) if stored is not None else fallback

    copay = supplied.copay if supplied.copay is not None else base.get("copay")

    try:
        return Plan(
            name=name,
            deductible=pick("deductible", Decimal(0)),
            deductible_met=pick("deductible_met", Decimal(0)),
            coinsurance_rate=pick("coinsurance_rate", Decimal(0)),
            oop_max=pick("oop_max", Decimal(0)),
            oop_met=pick("oop_met", Decimal(0)),
            copay=Decimal(copay) if copay is not None else None,
        )
    except PlanError as exc:
        # The user's figures are incoherent — a 422 with the engine's own message is
        # more useful than a generic validation error.
        raise HTTPException(422, str(exc)) from exc


# ------------------------------------------------------------------- routes ----

@router.get("/procedures")
def get_procedures(conn: sqlite3.Connection = Depends(db.get_db),
                   modality: str | None = Query(default=None)) -> list[dict]:
    rows = catalogue.list_procedures(conn)
    if modality:
        rows = [r for r in rows if r["modality"].lower() == modality.lower()]
    return rows


@router.get("/hospitals")
def get_hospitals(conn: sqlite3.Connection = Depends(db.get_db)) -> list[dict]:
    return catalogue.list_hospitals(conn)


@router.get("/payers")
def get_payers(conn: sqlite3.Connection = Depends(db.get_db)) -> list[dict]:
    return catalogue.list_payers(conn)


@router.get("/plans")
def get_plans(conn: sqlite3.Connection = Depends(db.get_db)) -> list[dict]:
    return catalogue.list_plans(conn)


@router.post("/estimate", response_model=EstimateResponse)
def post_estimate(body: EstimateRequest,
                  conn: sqlite3.Connection = Depends(db.get_db)) -> EstimateResponse:
    rows = catalogue.rates_for(
        conn, body.procedure_code, body.payer_slug, body.hospital_slug
    )
    if not rows:
        # Absence is a real answer here, and a common one: not every hospital
        # publishes every code for every payer. Saying so is more honest than
        # returning an empty list the client has to interpret.
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"No published rate for procedure {body.procedure_code} with "
            f"{body.payer_slug}"
            + (f" at {body.hospital_slug}." if body.hospital_slug else
               " at any hospital in the snapshot."),
        )

    plan = _build_plan(conn, body.plan)

    results: list[HospitalEstimate] = []
    for row in rows:
        rate_low = Decimal(row["rate_low"])
        rate_high = Decimal(row["rate_high"])
        result = compute_estimate(rate_low, rate_high, plan)

        plan_count = int(row["plan_count"])
        note = (
            f"{plan_count} plan-level rates were published for this procedure; the "
            f"range above spans the lowest and highest of them."
            if plan_count > 1 else
            "One rate was published for this procedure."
        )

        results.append(HospitalEstimate(
            hospital_slug=row["hospital_slug"],
            hospital_name=row["hospital_name"],
            health_system=row["health_system"],
            city=row["city"],
            rate_low=money(rate_low),
            rate_high=money(rate_high),
            estimate_low=result.low,
            estimate_high=result.high,
            steps=[StepOut(label=s.label, detail=s.detail, amount=s.amount)
                   for s in result.steps],
            source=SourceOut(
                file=row["source_file"],
                url=row["mrf_url"],
                retrieved_on=row["mrf_retrieved_on"],
                plan_count=plan_count,
                note=note,
            ),
        ))

    # Ranked by the upper bound: when comparing, the figure that should drive a
    # decision is the worst case, not the best one.
    results.sort(key=lambda r: (r.estimate_high, r.estimate_low))

    first = rows[0]
    return EstimateResponse(
        procedure_code=first["procedure_code"],
        procedure_name=first["procedure_name"],
        plain_name=first["plain_name"],
        payer_name=first["payer_name"],
        plan_name=plan.name,
        results=results,
        cheapest_hospital_slug=results[0].hospital_slug if results else None,
    )
