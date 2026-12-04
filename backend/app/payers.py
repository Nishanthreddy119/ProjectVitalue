"""Payer-name canonicalization.

This is the component the week-1 data gate proved was necessary. Exact string matching
across the four Chicagoland systems reported **zero** shared payers. After mapping the
raw strings onto canonical insurers, four payers turned out to be present in all four
systems. The overlap was always there; the names hid it.

Three distinct problems are responsible, and each needs different handling:

* **Abbreviation.** Northwestern writes `BCBS BCS` and `AET` where Advocate writes
  `Blue Cross Blue Shield PPO` and `Aetna Choice POS II`.
* **Embedded contract identifiers.** `FIRST HEALTH PLAN [6034]` carries an internal
  identifier that varies by contract and must be stripped before matching.
* **Category confusion.** Rental PPO networks, Medicare Advantage products and
  Medicaid plans all appear in the same column as commercial insurers. They are not
  the same kind of thing, and the schema keeps them apart.

The rule that matters most is the last one in this file: **an unrecognised payer
string raises.** Silently dropping unmapped rows would make the database quietly
incomplete, and a quietly incomplete price comparison is worse than none — the user
would be shown "the cheapest of three hospitals" when a fourth, cheaper row had been
discarded for having an unfamiliar name. Loading is meant to fail loudly and be fixed
by adding a pattern here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Bracketed internal contract identifiers: "FIRST HEALTH PLAN [6034]".
CONTRACT_ID = re.compile(r"\[[^\]]*\]")
# Collapse punctuation and runs of whitespace so patterns need not anticipate them.
NOISE = re.compile(r"[^A-Z0-9 ]+")
SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class Payer:
    slug: str
    canonical_name: str
    payer_type: str = "commercial"


# Canonical insurers. The first four are the ones present in every sampled system and
# are what the MVP is built against.
AETNA = Payer("aetna", "Aetna")
BCBS = Payer("bcbs", "Blue Cross Blue Shield")
CIGNA = Payer("cigna", "Cigna")
UHC = Payer("uhc", "UnitedHealthcare")
HUMANA = Payer("humana", "Humana")
MOLINA = Payer("molina", "Molina Healthcare")
AMBETTER = Payer("ambetter", "Centene / Ambetter")

COUNTYCARE = Payer("countycare", "CountyCare", "medicaid")
MERIDIAN = Payer("meridian", "Meridian", "medicaid")
YOUTHCARE = Payer("youthcare", "YouthCare", "medicaid")
ESSENCE = Payer("essence", "Essence Healthcare", "medicare_advantage")

# Rental and leased networks. Kept as a separate payer_type so they are never offered
# to a user as "your insurance" — see networks table in 004_catalogue.sql.
MULTIPLAN = Payer("multiplan", "MultiPlan / PHCS", "rental_network")
HEALTHLINK = Payer("healthlink", "HealthLink", "rental_network")
FIRSTHEALTH = Payer("firsthealth", "First Health Network", "rental_network")
ALLIANCE = Payer("alliance", "The Alliance", "rental_network")

# Ordered: the first pattern that matches wins, so the more specific must come first.
# `BCBS` before any bare `BC`, `UNITED HEALTHCARE` before `UNITED`.
CANON: list[tuple[re.Pattern[str], Payer]] = [
    (re.compile(r"\b(AETNA|AET|AETNA CHOICE|AETNA BETTER HEALTH)\b"), AETNA),
    (re.compile(r"\b(BCBS|BLUE CROSS|BLUECROSS|BLUE SHIELD|BCBSIL|BCS|HCSC)\b"), BCBS),
    (re.compile(r"\b(CIGNA|CGNA|CIGNA HEALTHSPRING)\b"), CIGNA),
    (re.compile(r"\b(UNITED ?HEALTH ?CARE|UNITEDHEALTHCARE|UHC|UNITED HEALTHCARE|"
                r"UMR|UNITED)\b"), UHC),
    (re.compile(r"\b(HUMANA|HUM)\b"), HUMANA),
    (re.compile(r"\bMOLINA\b"), MOLINA),
    (re.compile(r"\b(AMBETTER|CENTENE)\b"), AMBETTER),

    (re.compile(r"\bCOUNTY ?CARE\b"), COUNTYCARE),
    (re.compile(r"\bMERIDIAN\b"), MERIDIAN),
    (re.compile(r"\bYOUTH ?CARE\b"), YOUTHCARE),
    (re.compile(r"\bESSENCE\b"), ESSENCE),

    (re.compile(r"\b(MULTIPLAN|MULTI PLAN|PHCS)\b"), MULTIPLAN),
    (re.compile(r"\bHEALTH ?LINK\b"), HEALTHLINK),
    (re.compile(r"\bFIRST ?HEALTH\b"), FIRSTHEALTH),
    (re.compile(r"\bTHE ALLIANCE\b"), ALLIANCE),
]

# The MVP's target set: the payers confirmed present across every sampled system.
SHARED_PAYERS = (AETNA, BCBS, CIGNA, UHC)

ALL_PAYERS = (
    AETNA, BCBS, CIGNA, UHC, HUMANA, MOLINA, AMBETTER,
    COUNTYCARE, MERIDIAN, YOUTHCARE, ESSENCE,
    MULTIPLAN, HEALTHLINK, FIRSTHEALTH, ALLIANCE,
)

# Rows in the rate columns that are not payer-specific at all. These are legitimate
# fields in the CMS schema and must be skipped rather than treated as unknown payers,
# or every file would fail to load.
NON_PAYER_COLUMNS = re.compile(
    r"\b(GROSS ?CHARGE|LIST ?PRICE|CASH ?(DISCOUNT|PRICE|RATE)|SELF ?PAY|"
    r"DISCOUNTED ?CASH|MIN(IMUM)?|MAX(IMUM)?|DE ?IDENTIFIED|UNINSURED)\b"
)


class UnknownPayer(LookupError):
    """A payer string no pattern recognises.

    Raised rather than returning None so that a load cannot complete while quietly
    discarding rows. The fix is always the same: look at the string, decide what kind
    of thing it is, and add a pattern to CANON above.
    """

    def __init__(self, raw: str, normalized: str) -> None:
        super().__init__(
            f"Unrecognised payer {raw!r} (normalized to {normalized!r}). "
            f"Add a pattern to CANON in app/payers.py, or to NON_PAYER_COLUMNS if "
            f"this is not a payer at all."
        )
        self.raw = raw
        self.normalized = normalized


def normalize(raw: str) -> str:
    """Upper-case, strip bracketed contract ids, drop punctuation, collapse spaces."""
    text = CONTRACT_ID.sub(" ", raw.upper())
    text = NOISE.sub(" ", text)
    return SPACES.sub(" ", text).strip()


def is_non_payer(raw: str) -> bool:
    """True for gross charge, cash price and similar non-payer rate columns."""
    return bool(NON_PAYER_COLUMNS.search(normalize(raw)))


def canonicalize(raw: str) -> Payer:
    """Map a raw payer string onto a canonical insurer, or raise.

    >>> canonicalize("BCBS BCS").slug
    'bcbs'
    >>> canonicalize("FIRST HEALTH PLAN [6034]").payer_type
    'rental_network'
    """
    if not raw or not raw.strip():
        raise UnknownPayer(raw, "")

    text = normalize(raw)
    for pattern, payer in CANON:
        if pattern.search(text):
            return payer
    raise UnknownPayer(raw, text)


def try_canonicalize(raw: str) -> Payer | None:
    """Non-raising form, for the loader's reporting pass over a whole file.

    Used to produce a complete list of unmapped names in one run rather than failing
    on the first — the loader then raises once, with every problem listed, which is a
    far shorter debugging loop than fixing them one at a time.
    """
    try:
        return canonicalize(raw)
    except UnknownPayer:
        return None
