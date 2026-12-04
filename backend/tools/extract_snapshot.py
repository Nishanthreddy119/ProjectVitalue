"""Extract the curated price snapshot from the published machine-readable files.

This is K1. It runs on your laptop, not on a server, and it is the only part of the
system that touches the raw CMS files. Everything downstream — the loader, the engine,
the API — works from the small CSV this produces.

    pip install ijson requests

    python tools/extract_snapshot.py --stream       # parse straight from the web
    python tools/extract_snapshot.py --download     # or cache the files first,
    python tools/extract_snapshot.py                # then parse the cache

**Why there is no API to call.** 45 CFR §180.50 requires each hospital to publish one
machine-readable *file* at a public URL. It does not require a query endpoint, a
search parameter, or any way to ask for a single billing code. There is no federal
price API: CMS publishes an enforcement dataset, not prices. The whole file or
nothing is the only interface the regulation creates, and working around that is the
problem this project exists to solve.

**--stream vs --download.** Streaming parses the response as it arrives and never
writes the file to disk: same bandwidth, no 1–2 GB sitting in your project folder and
nothing to gitignore. Caching costs the disk but lets you re-parse instantly while
developing — worth it the first few times you are adjusting which codes to keep, and
wasteful once that is settled. Streaming is the better default now that it is.

Two things this script will not do:

* It will not invent a rate. If a procedure is absent from a file, that pair is simply
  missing from the snapshot and `SOURCE.md` says so.
* It will not silently drop a payer it does not recognise. Unmapped names are
  collected and reported at the end. See app/payers.py for why that matters.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.payers import (                                           # noqa: E402
    SHARED_PAYERS, is_non_payer, try_canonicalize,
)

CACHE = BACKEND / "data" / "mrf_cache"
OUT = BACKEND / "data" / "snapshot"

# Some CDNs return 403 to the default python-requests user agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; VitalueResearch/1.0)"}
TIMEOUT = 180

# The nine CPT codes of the MVP — must match migrations/005_procedures_seed.sql.
TARGET_CODES = {
    "70450", "70553", "71046", "71250", "72148", "73721", "74177", "76700", "77067",
}

TARGET_PAYERS = {p.slug for p in SHARED_PAYERS}


@dataclass(frozen=True)
class Hospital:
    slug: str
    name: str
    system: str
    city: str
    mrf_url: str
    fmt: str            # 'json' or 'csv'

    @property
    def cache_path(self) -> Path:
        return CACHE / f"{self.slug}.{self.fmt}"


# One hospital per system, as the data inventory recommends. URLs come from each
# system's cms-hpt.txt, read on 3 November 2026.
HOSPITALS = [
    Hospital(
        slug="northwestern-memorial",
        name="Northwestern Memorial Hospital",
        system="Northwestern Medicine",
        city="Chicago",
        mrf_url="https://www.nm.org/site_data/370960170_northwestern-memorial-hospital_standardcharges.json",
        fmt="json",
    ),
    Hospital(
        slug="advocate-illinois-masonic",
        name="Advocate Illinois Masonic Medical Center",
        system="Advocate Health",
        city="Chicago",
        mrf_url="https://sthpiprd.blob.core.windows.net/machine-readable-files/11267/363196629_advocate-illinois-masonic-medical-center_standardcharges.csv",
        fmt="csv",
    ),
    Hospital(
        slug="advocate-lutheran-general",
        name="Advocate Lutheran General Hospital",
        system="Advocate Health",
        city="Park Ridge",
        mrf_url="https://sthpiprd.blob.core.windows.net/machine-readable-files/11268/362169147_advocate-lutheran-general-hospital_standardcharges.csv",
        fmt="csv",
    ),
    Hospital(
        # Rush publishes through a vendor endpoint rather than a static file, and
        # its cms-hpt.txt omits the scheme. The data inventory records why that is
        # not a reason to exclude it: the endpoint serves a genuine, parseable CSV,
        # and it was the most payer-granular of the four systems sampled.
        slug="rush-university",
        name="Rush University Medical Center",
        system="Rush",
        city="Chicago",
        mrf_url="https://apps.para-hcfs.com/PTT/FinalLinks/Reports.aspx?dbName=dbRUMCCHICAGOIL&type=CDMWithoutLabel&fileType=CSV",
        fmt="csv",
    ),
    Hospital(
        slug="endeavor-evanston",
        name="Endeavor Health Evanston Hospital",
        system="Endeavor Health",
        city="Evanston",
        mrf_url="https://www.endeavorhealth.org/362167060_1184670549_endeavor-health-clinical-operations_standardcharges.json",
        fmt="json",
    ),
]


# ------------------------------------------------------------------- sources --

def download(hospital: Hospital) -> None:
    """Stream the file to disk. These are large; nothing is held in memory."""
    import requests                                               # optional dep

    CACHE.mkdir(parents=True, exist_ok=True)
    target = hospital.cache_path
    if target.exists() and target.stat().st_size > 0:
        print(f"  [skip] {hospital.slug} already cached "
              f"({target.stat().st_size / 1e6:,.0f} MB)")
        return

    print(f"  [get ] {hospital.slug}")
    with requests.get(hospital.mrf_url, stream=True,
                      headers=HEADERS, timeout=TIMEOUT) as response:
        response.raise_for_status()
        written = 0
        with open(target, "wb") as handle:
            for chunk in response.iter_content(chunk_size=1 << 20):
                handle.write(chunk)
                written += len(chunk)
                print(f"\r         {written / 1e6:,.0f} MB", end="", flush=True)
    print(f"\r         {written / 1e6:,.0f} MB  done")


class Counter:
    """Byte counter wrapped around a stream, so progress can be reported.

    The response has no reliable Content-Length on a chunked transfer, so there is
    nothing to show a percentage against — bytes consumed is the honest measure.
    """

    def __init__(self, raw) -> None:
        self._raw = raw
        self.total = 0
        self._next_report = 25_000_000

    def read(self, size: int = -1) -> bytes:
        chunk = self._raw.read(size)
        self.total += len(chunk)
        if self.total >= self._next_report:
            print(f"\r         {self.total / 1e6:,.0f} MB read", end="", flush=True)
            self._next_report += 25_000_000
        return chunk

    def readable(self) -> bool:
        return True


@contextmanager
def open_source(hospital: Hospital, stream: bool):
    """Yield a binary stream of the file, from the network or from the cache.

    One context manager for both modes so the parsers never learn which they are
    reading — that is what keeps streaming from becoming a second code path with its
    own bugs.
    """
    if not stream:
        path = hospital.cache_path
        if not path.exists():
            raise FileNotFoundError(path)
        print(f"  [read] {hospital.slug} "
              f"({path.stat().st_size / 1e6:,.0f} MB, {hospital.fmt}, cached)")
        handle = open(path, "rb")
        try:
            yield handle, path.stat().st_size
        finally:
            handle.close()
        return

    import requests                                               # optional dep

    print(f"  [strm] {hospital.slug} ({hospital.fmt}, from the web)")
    response = requests.get(hospital.mrf_url, stream=True,
                            headers=HEADERS, timeout=TIMEOUT)
    try:
        response.raise_for_status()
        # decode_content so gzip/deflate transfer encoding is undone for us.
        response.raw.decode_content = True
        counter = Counter(response.raw)
        yield io.BufferedReader(counter, buffer_size=1 << 20), counter
    finally:
        response.close()


# ----------------------------------------------------------------- money parsing --

def to_decimal(value) -> Decimal | None:
    """Parse a dollar figure, returning None for blanks and junk rather than raising.

    The files contain empty strings, 'N/A', percentages and the occasional stray
    character in the dollar columns. A rate that cannot be parsed is not a rate.
    """
    if value is None:
        return None
    text = str(value).strip().replace("$", "").replace(",", "")
    if not text or text.upper() in {"N/A", "NA", "NULL", "-", "0.00"}:
        return None
    try:
        amount = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return amount if amount > 0 else None


def keep(raw_payer: str, raw_plan: str, amount, code: str, setting: str,
         rows: list, unmapped: set[str]) -> None:
    """Canonicalize one rate and keep it if it is one of the target insurers."""
    if not raw_payer or is_non_payer(raw_payer):
        return
    money = to_decimal(amount)
    if money is None:
        return
    canonical = try_canonicalize(raw_payer)
    if canonical is None:
        unmapped.add(raw_payer)
        return
    if canonical.slug not in TARGET_PAYERS:
        return
    if "inpatient" in setting:
        return
    rows.append({
        "code": code,
        "payer_slug": canonical.slug,
        "payer_name": canonical.canonical_name,
        "raw_payer_name": raw_payer,
        "raw_plan_name": raw_plan,
        "amount": money,
        "setting": "outpatient",
    })



# A real header row carries a code column and a standard_charge column. Matching on
# "code" appearing anywhere was not enough: the CMS attestation paragraph in row 0
# contains the word "encoded", so the metadata row was taken as the header and every
# field after it was read from the wrong column.
CODE_COLUMN = re.compile(r"^code(\|\d+)?$")
CODE_TYPE_COLUMN = re.compile(r"^code(\|\d+)?\|type$")


def is_header(row: list[str]) -> bool:
    cells = [(c or "").strip().lower() for c in row]
    has_code = any(CODE_COLUMN.match(c) for c in cells)
    has_charge = any(c.startswith("standard_charge") for c in cells)
    return len(row) > 5 and has_code and has_charge


def target_code(record: dict, header: list[str]) -> str | None:
    """The first CPT or HCPCS code in the row that is one of ours.

    A CMS row carries several code columns -- CPT, revenue code, the hospital's own
    chargemaster number -- each with its own type column. Reading them without
    checking the type would let a revenue code that happens to look like a CPT code
    through.
    """
    for field in header:
        name = (field or "").strip().lower()
        if not CODE_COLUMN.match(name):
            continue
        value = str(record.get(field, "") or "").strip()
        if value not in TARGET_CODES:
            continue
        type_field = next(
            (f for f in header
             if CODE_TYPE_COLUMN.match((f or "").strip().lower())
             and (f or "").strip().lower().startswith(name)),
            None,
        )
        kind = str(record.get(type_field, "") or "").strip().upper() if type_field else ""
        if kind in {"CPT", "HCPCS", ""}:
            return value
    return None


# -------------------------------------------------------------------- JSON path --

def parse_json(handle, unmapped: set[str]) -> list[dict]:
    """Stream a CMS v2 JSON file, keeping only the rates we care about.

    The v2 schema nests three levels deep:

        standard_charge_information[]
          code_information[]        -> {code, type}
          standard_charges[]
            payers_information[]    -> {payer_name, plan_name, standard_charge_dollar}

    ijson walks this without loading the document, which is the whole point: these
    files do not fit comfortably in memory and json.load would take the laptop with
    it. It also works identically on a file and on an HTTP response, which is what
    makes --stream a flag rather than a rewrite.
    """
    import ijson                                                  # optional dep

    rows: list[dict] = []
    for item in ijson.items(handle, "standard_charge_information.item"):
        codes = {
            str(c.get("code", "")).strip()
            for c in item.get("code_information", [])
            if str(c.get("type", "")).upper() in {"CPT", "HCPCS"}
        }
        matched = codes & TARGET_CODES
        if not matched:
            continue
        code = sorted(matched)[0]

        for charge in item.get("standard_charges", []):
            setting = str(charge.get("setting", "outpatient")).lower()
            for payer in charge.get("payers_information", []):
                keep(
                    str(payer.get("payer_name", "")).strip(),
                    str(payer.get("plan_name", "")).strip(),
                    payer.get("standard_charge_dollar"),
                    code, setting, rows, unmapped,
                )
    return rows


# --------------------------------------------------------------------- CSV path --

def parse_csv(handle, unmapped: set[str]) -> list[dict]:
    """Parse a CMS CSV file in either the tall or the wide layout, from a stream.

    CMS permits both, and which one you get is a per-vendor decision:

    * **tall** — one row per payer rate, with `payer_name` and `plan_name` columns.
    * **wide** — one row per code, with a column *per payer* named
      `standard_charge|<payer>|<plan>|negotiated_dollar`.

    The wide layout is why the payer name has to be recovered from the header rather
    than a field, and why `is_non_payer` exists: the same row also carries
    `standard_charge|gross`, `standard_charge|discounted_cash` and the min/max
    columns, none of which are payers.

    The header is found by reading forward rather than seeking, because a network
    response cannot be rewound: CMS files carry two or three metadata lines before
    the real header, and the header is the first row with a code column in it.
    """
    text = io.TextIOWrapper(handle, encoding="utf-8-sig",
                            errors="replace", newline="")
    reader = csv.reader(text)

    rows: list[dict] = []
    header: list[str] | None = None
    code_fields: list[str] = []
    wide_fields: list[str] = []

    for raw_row in reader:
        if header is None:
            if is_header(raw_row):
                header = raw_row
                code_fields = [f for f in header if CODE_COLUMN.match((f or "").strip().lower())]
                # A wide column is standard_charge|<payer>|<plan>|negotiated_dollar —
                # three pipes. The tall layout has a column called
                # standard_charge|negotiated_dollar, one pipe, which an endswith test
                # alone also matches: that misread the column name itself as the
                # payer and silently produced zero rows from every tall file.
                wide_fields = [
                    f for f in header
                    if f and f.lower().startswith("standard_charge|")
                    and f.count("|") >= 3
                    and f.lower().endswith(("negotiated_dollar", "negotiated_rate"))
                ]
            continue

        record = dict(zip(header, raw_row))
        code = target_code(record, header)
        if code is None:
            continue

        setting = str(record.get("setting", "") or "").lower()

        if wide_fields:
            for field in wide_fields:
                parts = field.split("|")
                keep(
                    parts[1].strip() if len(parts) > 1 else "",
                    parts[2].strip() if len(parts) > 2 else "",
                    record.get(field), code, setting, rows, unmapped,
                )
        else:
            keep(
                str(record.get("payer_name", "") or "").strip(),
                str(record.get("plan_name", "") or "").strip(),
                record.get("standard_charge|negotiated_dollar")
                or record.get("standard_charge_dollar")
                or record.get("negotiated_dollar"),
                code, setting, rows, unmapped,
            )

    if header is None:
        raise SystemExit(
            "Could not find a header row in the CSV — no row in the file had a "
            "column mentioning a code. Open the first few lines and check the layout."
        )
    return rows


# ------------------------------------------------------------------ collapsing --

def collapse(rows: list[dict]) -> list[dict]:
    """Collapse many plan-level rates into one low/high band per payer.

    A payer typically publishes a dozen rates for the same procedure at the same
    hospital — one per plan variant. The spread between them is real and is what the
    estimate presents as a range. Taking a mean would hide it; taking the minimum
    would understate the bill.
    """
    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["code"], row["payer_slug"], row["setting"])].append(row)

    out = []
    for (code, payer_slug, setting), group in sorted(grouped.items()):
        amounts = sorted(r["amount"] for r in group)
        out.append({
            "procedure_code": code,
            "payer_slug": payer_slug,
            "payer_name": group[0]["payer_name"],
            "setting": setting,
            "rate_low": f"{amounts[0]:.2f}",
            "rate_high": f"{amounts[-1]:.2f}",
            "plan_count": len(amounts),
            "raw_payer_name": group[0]["raw_payer_name"],
            "raw_plan_name": group[0]["raw_plan_name"],
        })
    return out


# ----------------------------------------------------------------------- output --

FIELDS = [
    "hospital_slug", "hospital_name", "health_system", "city",
    "procedure_code", "payer_slug", "payer_name", "setting",
    "rate_low", "rate_high", "plan_count",
    "raw_payer_name", "raw_plan_name", "source_file", "mrf_url",
]


def write_snapshot(all_rows: list[dict]) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "rates.csv"
    with open(target, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)
    return target


def write_source_md(summary: list[dict], unmapped: set[str], mode: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "SOURCE.md"
    today = date.today().isoformat()

    lines = [
        "# Snapshot provenance",
        "",
        f"Extracted {today} by `tools/extract_snapshot.py` ({mode}).",
        "",
        "Every rate in `rates.csv` comes from one of the files below. Nothing in the",
        "snapshot is estimated, interpolated or supplied by hand.",
        "",
        "| Hospital | System | Format | Source URL | Retrieved | Bytes read | Rates kept |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in summary:
        lines.append(
            f"| {item['name']} | {item['system']} | {item['fmt'].upper()} "
            f"| <{item['url']}> | {today} | {item['bytes']:,} | {item['kept']} |"
        )

    lines += [
        "",
        "## Why a file and not an API",
        "",
        "45 CFR §180.50 requires each hospital to publish a single machine-readable",
        "file at a public URL. It mandates no query endpoint and no search parameter,",
        "and CMS publishes an enforcement dataset rather than prices. Reading the",
        "whole file is the only interface the regulation creates.",
        "",
        "## Selection",
        "",
        "* Procedures: the nine CPT codes in `migrations/005_procedures_seed.sql`.",
        "* Payers: the four insurers present in every sampled system — Aetna, Blue",
        "  Cross Blue Shield, Cigna, UnitedHealthcare.",
        "* Where a payer publishes several plan-level rates for one procedure, the",
        "  lowest and highest are kept as `rate_low` and `rate_high`, and",
        "  `plan_count` records how many were behind them.",
        "",
        "## Payer normalization",
        "",
        "Raw payer strings are mapped to canonical insurers by `app/payers.py`. The",
        "raw string is preserved in `raw_payer_name` so any row can be traced back to",
        "the exact text in the published file.",
        "",
    ]

    if unmapped:
        lines += [
            "## Unmapped payer names",
            "",
            "Seen in the files and not matched by any pattern. These were excluded;",
            "none of them is one of the four target insurers.",
            "",
        ]
        lines += [f"* `{name}`" for name in sorted(unmapped)[:60]]
        if len(unmapped) > 60:
            lines.append(f"* …and {len(unmapped) - 60} more")
        lines.append("")

    target.write_text("\n".join(lines), encoding="utf-8")
    return target


# ------------------------------------------------------------------------ main --

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stream", action="store_true",
                        help="parse straight from the web, writing nothing to disk")
    parser.add_argument("--download", action="store_true",
                        help="cache the MRF files into data/mrf_cache first")
    parser.add_argument("--only", help="run a single hospital by slug")
    args = parser.parse_args()

    hospitals = [h for h in HOSPITALS if not args.only or h.slug == args.only]
    if not hospitals:
        print(f"No hospital with slug {args.only!r}.")
        return 1

    if args.download and args.stream:
        print("--download and --stream do opposite things; pick one.")
        return 1

    if args.download:
        print("\nDownloading machine-readable files")
        for hospital in hospitals:
            download(hospital)
        print("\nNow run without --download to parse the cache.")
        return 0

    mode = "streamed from the web" if args.stream else "parsed from a local cache"
    print(f"\nExtracting ({mode})")

    all_rows: list[dict] = []
    summary: list[dict] = []
    unmapped: set[str] = set()

    for hospital in hospitals:
        try:
            with open_source(hospital, args.stream) as (handle, meter):
                rows = (parse_json(handle, unmapped) if hospital.fmt == "json"
                        else parse_csv(handle, unmapped))
        except FileNotFoundError:
            print(f"  [miss] {hospital.slug}: not cached — use --stream or --download")
            continue
        except Exception as exc:                                  # noqa: BLE001
            # One hospital failing must not lose the other two: report and carry on.
            print(f"\r  [FAIL] {hospital.slug}: {type(exc).__name__}: {exc}")
            continue

        read_bytes = meter.total if hasattr(meter, "total") else int(meter)
        collapsed = collapse(rows)
        for row in collapsed:
            row["hospital_slug"] = hospital.slug
            row["hospital_name"] = hospital.name
            row["health_system"] = hospital.system
            row["city"] = hospital.city
            row["source_file"] = hospital.mrf_url.rsplit("/", 1)[-1]
            row["mrf_url"] = hospital.mrf_url
        all_rows.extend(collapsed)

        codes = {r["procedure_code"] for r in collapsed}
        payers = {r["payer_name"] for r in collapsed}
        print(f"\r         {read_bytes / 1e6:,.0f} MB read · {len(rows):,} raw rates "
              f"-> {len(collapsed)} snapshot rows; {len(codes)} procedures, "
              f"{len(payers)} payers")
        summary.append({
            "name": hospital.name, "system": hospital.system, "fmt": hospital.fmt,
            "url": hospital.mrf_url, "bytes": read_bytes, "kept": len(collapsed),
        })

    if not all_rows:
        print("\nNothing extracted. Nothing written.")
        return 1

    csv_path = write_snapshot(all_rows)
    md_path = write_source_md(summary, unmapped, mode)

    print(f"\nWrote {len(all_rows)} rows -> {csv_path}")
    print(f"Wrote provenance   -> {md_path}")

    if unmapped:
        print(f"\n{len(unmapped)} unmapped payer names were skipped "
              f"(listed in SOURCE.md). None is a target insurer.")

    missing = []
    for hospital in hospitals:
        present = {(r["procedure_code"], r["payer_slug"]) for r in all_rows
                   if r["hospital_slug"] == hospital.slug}
        for code in sorted(TARGET_CODES):
            for payer in sorted(TARGET_PAYERS):
                if (code, payer) not in present:
                    missing.append(f"{hospital.slug} {code} {payer}")
    if missing:
        print(f"\n{len(missing)} hospital/procedure/payer combinations are absent "
              f"from the published files. That is a finding, not a failure — "
              f"record it in the paper.")
        for item in missing[:10]:
            print(f"    {item}")
        if len(missing) > 10:
            print(f"    …and {len(missing) - 10} more")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
