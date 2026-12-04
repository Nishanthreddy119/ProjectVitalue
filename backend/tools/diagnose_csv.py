"""Work out why a CMS CSV did not parse.

    python tools/diagnose_csv.py advocate-illinois-masonic

Prints the preamble, the row the extractor thinks is the header, how that header was
classified (tall or wide), and the first row carrying one of the target CPT codes.
Nothing is written; this only reads.

CMS permits several layouts and vendors interpret the spec differently, so when a
file yields nothing the question is always the same: which column holds the code,
which holds the payer, and which holds the dollar figure. This answers it in one run
rather than by opening a 110 MB file in a text editor.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from tools.extract_snapshot import HOSPITALS, TARGET_CODES      # noqa: E402

csv.field_size_limit(10_000_000)


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python tools/diagnose_csv.py <hospital-slug>")
        print("slugs:", ", ".join(h.slug for h in HOSPITALS))
        return 1

    slug = sys.argv[1]
    hospital = next((h for h in HOSPITALS if h.slug == slug), None)
    if hospital is None:
        print(f"No hospital {slug!r}.")
        return 1

    path = hospital.cache_path
    if not path.exists():
        print(f"Not cached: {path}")
        return 1

    print(f"\nFile: {path.name}  ({path.stat().st_size / 1e6:,.0f} MB)")

    # ---- raw first lines -------------------------------------------------------
    print("\n--- first 6 physical lines, truncated to 300 characters ------------")
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        for index, line in enumerate(handle):
            if index >= 6:
                break
            print(f"{index}: {line.rstrip()[:300]}")

    # ---- header detection ------------------------------------------------------
    header = None
    header_index = -1
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
        for index, row in enumerate(csv.reader(handle)):
            if index > 12:
                break
            if len(row) > 3 and any("code" in c.lower() for c in row):
                header, header_index = row, index
                break

    if header is None:
        print("\nNo header row found in the first 12 rows. The extractor would stop "
              "here.\nLook at the lines above and tell me which one is the header.")
        return 1

    print(f"\n--- header found at row {header_index}, {len(header)} columns -------")
    for name in header:
        print(f"    {name}")

    # ---- classification --------------------------------------------------------
    code_fields = [f for f in header if f and "code" in f.lower()]
    wide_fields = [f for f in header
                   if f and f.lower().startswith("standard_charge|")
                   and f.count("|") >= 3
                   and f.lower().endswith(("negotiated_dollar", "negotiated_rate"))]
    dollar_like = [f for f in header
                   if f and ("negotiated" in f.lower() or "charge" in f.lower())]

    print("\n--- how the extractor reads this header ----------------------------")
    print(f"  code columns      : {code_fields or 'NONE — this is the problem'}")
    print(f"  wide payer columns: {len(wide_fields)}")
    if wide_fields[:5]:
        for f in wide_fields[:5]:
            print(f"      {f}")
        if len(wide_fields) > 5:
            print(f"      …and {len(wide_fields) - 5} more")
    print(f"  layout            : {'WIDE' if wide_fields else 'TALL'}")
    print(f"  payer_name column : {'YES' if 'payer_name' in header else 'NO'}")
    print(f"  dollar-ish columns: {dollar_like[:8]}")

    # ---- a real row ------------------------------------------------------------
    print("\n--- first row containing one of the nine target codes --------------")
    found = 0
    seen_codes: set[str] = set()
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.reader(handle)
        for _ in range(header_index + 1):
            next(reader, None)
        for row in reader:
            record = dict(zip(header, row))
            values = {str(v).strip() for v in record.values()}
            hit = values & TARGET_CODES
            if not hit:
                continue
            seen_codes |= hit
            if found == 0:
                for name, value in record.items():
                    text = str(value).strip()
                    if text:
                        print(f"    {name} = {text[:120]}")
            found += 1
            if found > 400:
                break

    if found == 0:
        print("    NONE — no row in the file carries any of the nine CPT codes.")
        print("    That would mean this hospital does not publish them, which is")
        print("    itself a finding. Check a code you know is there to be sure.")
    else:
        print(f"\n    {found}+ rows carry a target code; codes seen: "
              f"{sorted(seen_codes)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
