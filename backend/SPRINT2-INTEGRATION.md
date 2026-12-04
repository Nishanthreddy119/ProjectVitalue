# Sprint 2 — how to drop this into your project

Everything here is **new files**. Nothing from Sprint 1 is modified except one line in
`app/main.py`.

## 1. Copy these into `backend/`

```
app/engine.py                     the cost-share engine          (K4)
app/payers.py                     payer canonicalization         (K3)
app/catalogue.py                  loader and queries             (K2/K3)
app/routes_estimate.py            the four endpoints             (K6)

migrations/004_catalogue.sql      catalogue schema               (K2)
migrations/005_procedures_seed.sql  the nine imaging procedures  (K2)

tools/extract_snapshot.py         MRF -> snapshot CSV            (K1)
tools/load_snapshot.py            snapshot CSV -> database

tests/conftest.py
tests/test_engine.py              35 tests
tests/test_payers.py              25 tests
tests/test_catalogue.py           23 tests
tests/test_estimate_api.py        21 tests
tests/fixtures/rates_sample.csv   synthetic fixture — NOT real price data
```

**Do not copy `app/db.py`.** The copy in this bundle is a stand-in used to run the
tests in isolation; you already have the real one from Sprint 1. The new code uses
only `db.get_db` and `db.migrate`, both of which your version provides.

## 2. One edit to `app/main.py`

Next to the existing auth router import:

```python
from .routes_estimate import router as estimate_router
```

and next to `app.include_router(auth_router)`:

```python
app.include_router(estimate_router)
```

## 3. Install the two new dependencies

```powershell
pip install hypothesis ijson requests
```

`hypothesis` is for the property tests. `ijson` and `requests` are used only by
`tools/extract_snapshot.py`, which runs on your laptop and never on a server.

## 4. Get the data

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

python tools/extract_snapshot.py --download     # ~1-2 GB, once, slow
python tools/extract_snapshot.py                # parse -> data/snapshot/
python tools/load_snapshot.py                   # -> database
```

The first command downloads one MRF per system into `backend/data/mrf_cache/`.
**Add `data/mrf_cache/` to `.gitignore`** — those files are enormous and must not be
committed. `data/snapshot/rates.csv` and `data/snapshot/SOURCE.md` *should* be
committed: they are the curated artefact the paper cites.

If a parse fails, run one hospital at a time to see which:

```powershell
python tools/extract_snapshot.py --only northwestern-memorial
```

An unrecognised payer name is reported, not fatal, and is listed in `SOURCE.md`. If one
of the four target insurers shows up as unmapped, add a pattern to `CANON` in
`app/payers.py` — that is the intended way to fix it.

## 5. Verify

```powershell
python -m pytest tests -v --cov=app --cov-report=term-missing
```

Expected: **104 passed**, coverage 99% on the new modules.

Then start the server and try it:

```
POST http://localhost:8000/estimate
{
  "procedure_code": "73721",
  "payer_slug": "bcbs",
  "plan": { "preset": "standard-ppo", "deductible_met": "1500", "oop_met": "0" }
}
```

## Security notes, unchanged from Sprint 1

* No secrets in any of these files. The new endpoints read public price data and
  accept plan figures in the request body without storing them.
* No protected health information enters the system. A plan's deductible and
  coinsurance are financial terms, not clinical data, and nothing is persisted.
* `data/mrf_cache/` is gitignored; `data/snapshot/` is committed and contains only
  public published prices.
