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

## Clearance route (locked)

Gate 1 locked **generator-emitted resolutions**, not dbt-simulated
clearance. Per SPEC §1.6 and §5.4: `exception_resolutions.csv` is
written by `src/generate.py`'s `add_ground_truth()`, in the same call
that appends each seeded ground-truth row — `exception_key` matches the
ground-truth grain (`invoice_line_id`, or `gl_entry_id` for GL-side
orphans), `owner` comes from a fixed reviewer pool, and `cleared_date` is
left blank for a randomly-chosen subset. It is the *sole* source for
`owner` and clearance status. The dbt conformed layer joins this table
in — it must never compute, simulate, or derive owner/status from
category, dollar amount, or any other signal. If a future session's dbt
model appears to be deriving clearance instead of joining it, that's a
spec violation, not a stylistic choice.

### Rule/resolution firewall

The four rule models (`rule_a_orphaned_reference`, `rule_b_tolerance`,
`rule_c_duplicate`, `rule_d_cutoff`) must never reference
`exception_resolutions` (staging or conformed), in either direction —
they implement pure SPEC §3 detection logic and must stay testable in
isolation, with no way for clearance/ownership data to leak into whether
a rule fires. Only `fct_exceptions`, the final aggregation step, is
allowed to join it in, and that join is a **LEFT JOIN** — a flag with no
matching resolution row must still appear (owner/status coalesced to a
safe default: `'unassigned'` / `'open'`) rather than being silently
dropped by an INNER JOIN. This matters most when a rule bug flags
something nothing has resolved yet: the LEFT JOIN keeps that visible
instead of hiding it. Verify with `grep -n exception_resolutions
src/dbt/models/marts/exceptions/*.sql` — the only hit should be in
`fct_exceptions.sql`.

## Generator conventions (`src/generate.py`)

- **Stdlib only** — `csv`, `random`, `datetime`, `dataclasses`. No
  pandas/numpy/Faker dependency for a script this size; keeps the repo
  runnable with a bare `python3` and no environment setup.
- **Deterministic seed** — one fixed `random.Random(SEED)` instance,
  threaded through every generation function (no bare calls to the
  global `random` module). Never reseed mid-run.
- **No emission from sets/dicts** — the row order of every output CSV
  must come from a list built in generation order. Never iterate a
  `set` or a `dict`'s keys/values to decide output order — Python's set
  iteration order isn't guaranteed stable across runs (hash
  randomization), and relying on it would silently break the
  byte-identical-rerun guarantee. Sets/dicts are fine for O(1)
  membership tests (`x in some_set`), never for row order.
- **Inject faults inline, not as a post-processing pass** — each fault
  category is seeded while the relevant table is being built, and the
  ground-truth row is appended at the same moment. This is what makes
  the "ground truth is authoritative, not derived" guarantee actually
  true rather than aspirational.
- **Anti-collision is enforced, not assumed** (SPEC §6) — after
  generation, the script re-checks all four rules' conditions against
  every *non-seeded* row and asserts zero accidental collisions:
  `check_rule_a_collisions` (po_id/po_line_id resolves, GRN exists on or
  before invoice_date, GL source_doc_id resolves), `check_rule_b_collisions`
  (tolerance), `find_rule_c_collisions` (duplicate), `check_rule_d_collisions`
  (cut-off period match), and `check_qty_equality` (qty_invoiced always
  equals both the PO's qty_ordered and, where a GRN exists, its
  qty_received — SPEC §3.1's quantity-mismatch check is unseeded, so this
  must hold everywhere). The Rule C check is **cross-pair**: it scans
  every invoice pair per supplier — across fault pools, not just within
  each of the 12 designated pairs — and excludes only the exact known
  pair (by `invoice_id`), never an entire fault category. Gate v0.4's
  boundary-control rows (§2.4) fall through these same scans since
  they're deliberately excluded from every seeded-fault set — a nonzero
  count anywhere is either a real generator bug or a boundary control
  that doesn't actually sit outside its threshold, and either way needs
  a real fix, not a loosened check.
- **IDs**: `{PREFIX}-2026-{seq:06d}` for headers (`PO-2026-000001`,
  `INV-2026-000001`, `GRN-2026-000001`, `GLE-2026-000001`), with
  `-L{seq:02d}` suffixed for line grain (`INV-2026-000001-L01`).
- **Money**: NZD, always rounded to cents (`round(x, 2)`) at the point
  a value is written, not before — avoid compounding rounding error
  across intermediate calculations. **Serialization**: every money
  field is written to CSV as `f"{value:.2f}"` (fixed 2-decimal string),
  never a bare float repr. Integer cents is an acceptable alternative
  representation if a future session switches to it, but pick one and
  apply it consistently across every money column — never mix the two
  within a run.
- **GST**: 15% flat, `gst_amount = round(subtotal * 0.15, 2)`,
  `total_incl_gst = subtotal + gst_amount`.
- **Dates**: ISO 8601 (`YYYY-MM-DD`), `YYYY-MM-DD HH:MM:SS` for the one
  datetime field (`pos_sales.transaction_datetime`).
- **Report date**: hardcoded constant (`REPORT_DATE`), not
  `datetime.now()` — a synthetic dataset must stay byte-identical on
  rerun regardless of when it's regenerated.

## dbt conventions (`src/dbt/`)

- **Explicit-cast staging convention** — every staging model casts every
  column whose target type isn't unambiguously a string to its
  SPEC.md-declared type (`cast(... as date)`, `decimal(10,2)`, etc.).
  Never trust `read_csv_auto`'s type inference just because it happens to
  match today — two real bugs came from this: `cleared_date` gets
  auto-inferred as a native `DATE` (so wrapping it in `nullif(col, '')`
  fails at bind time comparing DATE to a string literal), and
  `account_code` (e.g. `"2100"`) gets auto-inferred as `BIGINT` even
  though SPEC.md §1.4 declares it a string. Before trusting inference on
  a new column, check it: `describe select * from
  read_csv_auto('../../data/<table>.csv')`.
- **Rule/resolution firewall** — see "Rule/resolution firewall" above.

## Verification

Two commands. Run the first after any change to `src/generate.py`, the
second after any change to `src/dbt/`, before committing either:

```
python3 src/generate.py && git diff --exit-code data/
```

This does all three checks in one line: regeneration (which internally
asserts the 50/16/14/12/8 fault-count split and raises `SystemExit` on
any anti-collision failure — see above), and `git diff --exit-code`
confirming the regenerated CSVs are byte-identical to what's committed.
Clean exit (`0`) means spec-compliant, anti-collision-clean, and still
deterministic. Any non-zero exit is a real problem, not a flaky check —
don't rerun-until-green, diagnose it.

```
cd src/dbt && export DBT_PROFILES_DIR=. && dbt build
```

Rebuilds every model and runs every test (generic + singular rule-sanity)
in one pass. Clean exit means all 18+ models built and all tests passed.
`dbt build` fails loud on a real SQL/test problem — same rule as above,
diagnose, don't retry-until-green.

## Documented simplifications

Generator-only conventions that aren't derivable from SPEC.md's schema
tables alone now live *in* SPEC.md, not here, so the spec stays the
single readable source of what the generator actually produces:

- Single-line-invoice constraint — SPEC.md §6
- Orphaned-reference sub-type split (3 bad `po_id` / 3 no-GRN / 2
  GL-side) — SPEC.md §2.1

See SPEC.md §9 for the change log entry that moved them.

## Code style

- Type-hinted, `@dataclass` per output row shape, one function per
  table-generation step, no premature abstraction across tables that
  don't share structure.
- No comments explaining *what* a line does; only *why*, where a
  convention above doesn't already cover it.

## Agent behavior rules

- **SPEC.md is read-only.** Don't edit it to make a discrepancy between
  spec and generator quietly disappear, and don't edit it in passing
  while doing something else. The only legitimate write path is an
  explicit, versioned instruction from the project owner — a numbered
  "gate" review, like the v0.2 → v0.3 bump in §9 — treat that as the
  sole exception, not a precedent for casual edits.
- **Stop at review points.** Each project phase (data generation → dbt
  project → scoring script → dashboard) ends with a stop, not a cascade
  into the next phase. Don't start dbt models after a data-generation
  run, don't start scoring after dbt, etc., without an explicit
  go-ahead.
- **HANDOFF.md ritual.** At every stop-at-review point, write or update
  a `HANDOFF.md` at repo root summarizing: what changed this session,
  what was verified, what's still open, and what the next session needs
  to know before touching anything. Treat it as the file a cold-start
  session reads first, before SPEC.md or the code.
- **Run verify after generator or dbt edits.** Any change to
  `src/generate.py` isn't done until the generator verify command has
  been run and passed; any change under `src/dbt/` isn't done until
  `dbt build` has been run and passed. No exceptions for "small"
  changes — determinism, anti-collision, and rule-sanity failures are
  exactly the kind of thing that look small and aren't.
