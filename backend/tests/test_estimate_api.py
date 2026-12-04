"""Tests for the catalogue and estimate endpoints — K6.

The sprint goal is stated as a demonstrable behaviour: *a POST /estimate call returns
a range, the steps, and a citation to the source file.* These tests assert that
sentence literally, then probe the ways it could be got wrong.
"""
from __future__ import annotations

from decimal import Decimal


def test_get_procedures(client):
    rows = client.get("/procedures").json()
    assert len(rows) == 9
    assert {"code", "plain_name", "modality", "hospital_count"} <= set(rows[0])


def test_get_procedures_filters_by_modality(client):
    rows = client.get("/procedures", params={"modality": "MRI"}).json()
    assert {r["code"] for r in rows} == {"70553", "72148", "73721"}


def test_get_hospitals_includes_the_source_file(client):
    rows = client.get("/hospitals").json()
    assert len(rows) == 3
    assert all(r["mrf_url"] for r in rows)
    assert all(r["mrf_retrieved_on"] == "2026-11-03" for r in rows)


def test_get_payers_excludes_rental_networks(client):
    slugs = {p["slug"] for p in client.get("/payers").json()}
    assert slugs == {"aetna", "bcbs"}


def test_get_plans_returns_the_presets_richest_last(client):
    plans = client.get("/plans").json()
    assert [p["slug"] for p in plans] == [
        "high-deductible", "standard-ppo", "low-deductible"
    ]


# --------------------------------------------------------------- the estimate --

STANDARD = {
    "procedure_code": "73721",
    "payer_slug": "bcbs",
    "plan": {"preset": "standard-ppo", "deductible_met": "1500", "oop_met": "0"},
}


def test_estimate_returns_a_range_steps_and_a_citation(client):
    """The sprint goal, asserted as written.

    Plan: standard PPO, deductible of 1,500 fully met, 20% coinsurance.
    Beta Medical publishes 900–1,000 for an MRI of the knee.
    With the deductible met, the patient owes 20%: 180 to 200.
    """
    body = client.post("/estimate", json=STANDARD).json()

    assert body["plain_name"] == "MRI of the knee"
    assert body["payer_name"] == "Blue Cross Blue Shield"
    assert len(body["results"]) == 3

    cheapest = body["results"][0]
    assert cheapest["hospital_slug"] == "beta-medical"
    assert Decimal(cheapest["estimate_low"]) == Decimal("180.00")
    assert Decimal(cheapest["estimate_high"]) == Decimal("200.00")

    assert [s["label"] for s in cheapest["steps"]] == [
        "Negotiated rate", "Deductible", "Coinsurance", "Subtotal",
        "Out-of-pocket maximum", "Your estimated cost",
    ]

    source = cheapest["source"]
    assert source["file"] == "beta_standardcharges.csv"
    assert source["retrieved_on"] == "2026-11-03"
    assert source["plan_count"] == 2
    assert "2 plan-level rates" in source["note"]


def test_results_are_ranked_by_the_upper_bound(client):
    body = client.post("/estimate", json=STANDARD).json()
    assert [r["hospital_slug"] for r in body["results"]] == [
        "beta-medical", "alpha-general", "gamma-hospital"
    ]
    highs = [Decimal(r["estimate_high"]) for r in body["results"]]
    assert highs == sorted(highs)
    assert body["cheapest_hospital_slug"] == "beta-medical"


def test_the_spread_between_hospitals_is_preserved(client):
    """The product's whole premise: the same study costs very different amounts."""
    body = client.post("/estimate", json=STANDARD).json()
    by_slug = {r["hospital_slug"]: r for r in body["results"]}
    assert Decimal(by_slug["gamma-hospital"]["estimate_high"]) == Decimal("520.00")
    assert Decimal(by_slug["beta-medical"]["estimate_high"]) == Decimal("200.00")


def test_unmet_deductible_charges_the_whole_rate(client):
    """Nothing paid yet: the 900 charge falls entirely inside the 1,500 deductible."""
    body = client.post("/estimate", json={
        **STANDARD,
        "plan": {"preset": "standard-ppo", "deductible_met": "0", "oop_met": "0"},
    }).json()
    cheapest = body["results"][0]
    assert Decimal(cheapest["estimate_low"]) == Decimal("900.00")
    assert Decimal(cheapest["estimate_high"]) == Decimal("1000.00")


def test_out_of_pocket_maximum_caps_the_estimate(client):
    """4,900 of the 5,000 maximum already paid, so nothing can exceed 100."""
    body = client.post("/estimate", json={
        **STANDARD,
        "plan": {"preset": "standard-ppo", "deductible_met": "0", "oop_met": "4900"},
    }).json()
    for result in body["results"]:
        assert Decimal(result["estimate_high"]) <= Decimal("100.00")


def test_explicit_figures_override_the_preset(client):
    body = client.post("/estimate", json={
        **STANDARD,
        "plan": {"preset": "standard-ppo", "deductible_met": "1500",
                 "oop_met": "0", "coinsurance_rate": "0.5"},
    }).json()
    assert Decimal(body["results"][0]["estimate_high"]) == Decimal("500.00")


def test_a_plan_with_no_preset_works_from_raw_figures(client):
    body = client.post("/estimate", json={
        "procedure_code": "73721",
        "payer_slug": "bcbs",
        "plan": {"deductible": "0", "deductible_met": "0",
                 "coinsurance_rate": "0.1", "oop_max": "9000", "oop_met": "0"},
    }).json()
    assert Decimal(body["results"][0]["estimate_high"]) == Decimal("100.00")


def test_narrowing_to_one_hospital(client):
    body = client.post("/estimate", json={
        **STANDARD, "hospital_slug": "gamma-hospital",
    }).json()
    assert len(body["results"]) == 1
    assert body["results"][0]["hospital_slug"] == "gamma-hospital"


def test_the_disclaimer_is_always_present(client):
    body = client.post("/estimate", json=STANDARD).json()
    assert "not a bill" in body["disclaimer"]
    assert "not a guarantee of price" in body["disclaimer"]


# ----------------------------------------------------------------- the errors --

def test_an_unpublished_procedure_says_so(client):
    """Absence is a real answer. 72148 is in the catalogue but nobody priced it."""
    response = client.post("/estimate", json={**STANDARD, "procedure_code": "72148"})
    assert response.status_code == 404
    assert "No published rate" in response.json()["detail"]


def test_an_unknown_hospital_says_so(client):
    response = client.post("/estimate", json={**STANDARD, "hospital_slug": "nowhere"})
    assert response.status_code == 404
    assert "nowhere" in response.json()["detail"]


def test_an_unknown_preset_plan_is_rejected(client):
    response = client.post("/estimate", json={
        **STANDARD, "plan": {"preset": "platinum-unicorn"},
    })
    assert response.status_code == 404
    assert "GET /plans" in response.json()["detail"]


def test_coinsurance_given_as_a_percentage_is_rejected(client):
    """A user typing 20 means 20%. Treating it as 2000% would be confidently wrong."""
    response = client.post("/estimate", json={
        **STANDARD,
        "plan": {"deductible": "0", "deductible_met": "0", "coinsurance_rate": "20",
                 "oop_max": "5000", "oop_met": "0"},
    })
    assert response.status_code == 422
    assert "0.2 for 20%" in response.text


def test_an_incoherent_plan_is_rejected_with_the_engine_message(client):
    """More paid toward the maximum than the maximum allows."""
    response = client.post("/estimate", json={
        **STANDARD,
        "plan": {"deductible": "0", "deductible_met": "0", "coinsurance_rate": "0.2",
                 "oop_max": "1000", "oop_met": "4000"},
    })
    assert response.status_code == 422
    assert "oop_met cannot exceed oop_max" in response.json()["detail"]


def test_a_negative_figure_is_rejected(client):
    response = client.post("/estimate", json={
        **STANDARD,
        "plan": {"deductible": "-100", "deductible_met": "0",
                 "coinsurance_rate": "0.2", "oop_max": "5000", "oop_met": "0"},
    })
    assert response.status_code == 422


def test_no_estimate_ever_exceeds_the_published_rate(client):
    """The invariant, asserted at the API boundary as well as in the engine."""
    for met in ["0", "750", "1500"]:
        body = client.post("/estimate", json={
            **STANDARD,
            "plan": {"preset": "standard-ppo", "deductible_met": met, "oop_met": "0"},
        }).json()
        for result in body["results"]:
            assert Decimal(result["estimate_high"]) <= Decimal(result["rate_high"])
            assert Decimal(result["estimate_low"]) <= Decimal(result["rate_low"])
