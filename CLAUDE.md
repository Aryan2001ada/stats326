# CLAUDE.md — working conventions for this repo

This file documents conventions for the B1 Exceptions & Efficiency Suite
project so future sessions (and future me) don't have to re-derive them.
`SPEC.md` is the source of truth for schema, fault taxonomy, and
thresholds — this file is about *how* we build against that spec, not
*what* it says.

## Layout (Portfolio Rule)

```
/data     generated CSVs — committed to git, not gitignored
/src      generator, and later: dbt project, scoring script
/output   run artifacts (generation summaries, later: dbt/scoring output)
```

- `SPEC.md` and `CLAUDE.md` live at repo root, not inside `/src`.
- Generated data is small (low thousands of rows/table) and fully
  deterministic, so it's committed rather than gitignored — the repo
  should be inspectable and buildable without running code first.
  Regenerate with `python3 src/generate.py`; a clean rerun overwrites
  `/data` with byte-identical output.

## Ground truth discipline

- `data/ground_truth_faults.csv` is written by the generator at
  data-creation time (faults are tracked *as they're injected*, never
  reverse-engineered by re-scanning the output afterwards).
- Ground truth is read **only** by the scoring script (`/src/scoring`,
  not yet built). Nothing in the detection layer (dbt models, rule SQL)
  may join to it, ever. This is the core integrity guarantee of the
  whole project — breaking it invalidates every precision/recall number.

## Generator conventions (`src/generate.py`)

- **Stdlib only** — `csv`, `random`, `datetime`, `dataclasses`. No
  pandas/numpy/Faker dependency for a script this size; keeps the repo
  runnable with a bare `python3` and no environment setup.
- **Deterministic seed** — one fixed `random.Random(SEED)` instance,
  threaded through every generation function (no bare calls to the
  global `random` module). Never reseed mid-run.
- **Inject faults inline, not as a post-processing pass** — each fault
  category is seeded while the relevant table is being built, and the
  ground-truth row is appended at the same moment. This is what makes
  the "ground truth is authoritative, not derived" guarantee actually
  true rather than aspirational.
- **Anti-collision is enforced, not assumed** (SPEC §6) — after
  generation, the script re-checks Rule B and Rule C conditions against
  every *non-seeded* row and asserts zero accidental collisions. If that
  ever fails, fix the generator (tighten ranges / perturb), don't loosen
  the check.
- **IDs**: `{PREFIX}-2026-{seq:06d}` for headers (`PO-2026-000001`,
  `INV-2026-000001`, `GRN-2026-000001`, `GLE-2026-000001`), with
  `-L{seq:02d}` suffixed for line grain (`INV-2026-000001-L01`).
- **Money**: NZD, always rounded to cents (`round(x, 2)`) at the point
  a value is written, not before — avoid compounding rounding error
  across intermediate calculations.
- **GST**: 15% flat, `gst_amount = round(subtotal * 0.15, 2)`,
  `total_incl_gst = subtotal + gst_amount`.
- **Dates**: ISO 8601 (`YYYY-MM-DD`), `YYYY-MM-DD HH:MM:SS` for the one
  datetime field (`pos_sales.transaction_datetime`).
- **Report date**: hardcoded constant (`REPORT_DATE`), not
  `datetime.now()` — a synthetic dataset must stay byte-identical on
  rerun regardless of when it's regenerated.

## Documented simplifications (revisit if a future session needs otherwise)

- Every `supplier_invoices` row is its own single-line invoice
  (`invoice_id` 1:1 with `invoice_line_id`). The spec's "header total
  repeated per line" nuance (§1.3) is real but only bites on multi-line
  invoices; this generator doesn't produce any yet. Flag before building
  Rule C in dbt if that assumption matters there.
- Orphaned-reference sub-type split (8 total, exact split not specified
  in SPEC §2.1): 3 bad `po_id`, 3 "PO with no GRN before invoicing", 2
  GL-side (`gl_extract.source_doc_id` doesn't resolve). Documented here
  since the spec only gives the category total.

## Code style

- Type-hinted, `@dataclass` per output row shape, one function per
  table-generation step, no premature abstraction across tables that
  don't share structure.
- No comments explaining *what* a line does; only *why*, where a
  convention above doesn't already cover it.
