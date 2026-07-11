# HANDOFF.md

Read this first, before SPEC.md or the code. Updated at every stop-at-
review point (CLAUDE.md → Agent behavior rules). Most recent session at
the top.

---

## Session: dbt-duckdb detection layer (staging → conformed → exceptions mart)

**What changed:**
- New `src/dbt/` dbt-duckdb project. Sources read `/data/*.csv` directly
  via `external_location` (`read_csv_auto`) — no seed/load step, no copy
  of the data.
- Three layers: `staging` (typed pass-through, 6 models, one per source
  table except `ground_truth_faults.csv` — deliberately not a source),
  `conformed` (business-conformed, adds `invoice_period`/`gl_period` for
  Rule D), `marts/exceptions` (`rule_a_orphaned_reference`,
  `rule_b_tolerance`, `rule_c_duplicate`, `rule_d_cutoff`,
  `three_way_match_qty_check` — defensive/unscored, kept out of the
  union — and `fct_exceptions`, the union of all four rules joined to
  `conformed_exception_resolutions` for owner/status/aging).
- 50 dbt tests: generic (unique/not_null/accepted_values/relationships)
  plus 5 singular rule-sanity tests in `src/dbt/tests/`. None of them
  reference `ground_truth_faults.csv` — that file is still not a dbt
  source anywhere in this project.
- `src/dbt/print_exceptions_summary.py` — reads the built warehouse,
  prints/writes `output/dbt_exceptions_summary.txt`.
- `.gitignore` added (`.venv/`, `src/dbt/target/`, `src/dbt/logs/`,
  `output/*.duckdb` — all regenerable build artifacts, not committed).
- README.md updated with build instructions and current status.

**What was verified:**
- `dbt build` (all 18 models + 50 tests): `PASS=68 WARN=0 ERROR=0`, on a
  clean rerun after the initial two bugs below were fixed.
- `dbt docs generate`: succeeded, catalog written.
- `fct_exceptions` totals by fault type: orphaned_reference=8,
  tolerance_price_variance=14, duplicate_invoice=12, cutoff_timing=16
  (50 total). This is a **descriptive** count from the detection layer,
  not a precision/recall claim — no comparison to ground truth was made
  or is possible from inside this project (see Ground truth discipline,
  CLAUDE.md). Whether these 50 flagged rows are *the same* 50 seeded
  rows is exactly what the scoring script (not yet built) exists to
  answer.
- `three_way_match_qty_check` returned 0 rows, as expected — the
  generator doesn't seed quantity mismatches (SPEC.md §6).

**Bugs hit and fixed (worth knowing for the next dbt change):**
1. `read_csv_auto` infers `exception_resolutions.cleared_date` as a
   native `DATE` column (empty cells → NULL automatically) — wrapping it
   in `nullif(cleared_date, '')` fails at bind time trying to compare a
   DATE column to a VARCHAR literal. Fixed by dropping the nullif in
   `stg_exception_resolutions.sql`; DuckDB's own inference already does
   the right thing.
2. `read_csv_auto` infers `gl_extract.account_code` (e.g. `"2100"`) as
   `BIGINT`, but SPEC.md §1.4 declares it a string. Fixed with an
   explicit `cast(account_code as varchar)` in `stg_gl_extract.sql`. If
   a future source column looks numeric but is spec'd as a string,
   check `describe select * from read_csv_auto(...)` before assuming
   the staging CAST is redundant.

**What's still open (SPEC.md §7 + this session):**
- Scoring script (`/src/scoring`) — the only place ground truth may be
  read. Needs to compute precision/recall per rule against
  `fct_exceptions` vs `ground_truth_faults.csv`, including the Rule C
  pair-membership convention (SPEC.md §4.4) and the qty-check exclusion.
- Power BI dashboard (SPEC.md §5) — not started.
- Multi-line invoices: still not generated (CLAUDE.md documented
  simplification, promoted into SPEC.md §6 in v0.3). If a future session
  adds them, Rule C's `total_incl_gst` handling needs re-verification —
  it currently reads the header total off every row, which is correct
  only because every invoice is single-line today.

**Before touching `src/dbt/` again:** run
`cd src/dbt && export DBT_PROFILES_DIR=. && dbt build` and confirm it's
still green before making further changes, per CLAUDE.md's verify rule
(that rule is stated for `src/generate.py`; treat it as the same
expectation for the dbt project until CLAUDE.md is updated to say so
explicitly).

---

## Session: SPEC.md v0.3 gate audit

Promoted the single-line-invoice constraint and orphaned-reference
sub-type split (3/3/2) from CLAUDE.md into SPEC.md (§2.1, §6, new §9
change log). Locked and documented the clearance route (generator-
emitted resolutions, SPEC.md §1.6/§5.4) — confirmed `generate.py` already
complies. Added CLAUDE.md conventions (money serialization, no emission
from sets/dicts, single verify command, cross-pair duplicate collision
check) and the Agent behavior rules section (SPEC.md read-only,
stop-at-review points, this file's ritual, mandatory verify after
generator edits). No `src/generate.py` or `/data` changes — all four new
conventions were already satisfied by the existing generator.

---

## Session: initial scaffold + generator

Portfolio Rule layout (`/data /src /output`), `README.md`, `CLAUDE.md`,
`SPEC.md` checked in. `src/generate.py` (stdlib-only, seeded,
deterministic) produces all six SPEC.md §1 source tables plus
`ground_truth_faults.csv` and `exception_resolutions.csv`, with exactly
the 50 seeded faults from SPEC.md §2.1 (16/14/12/8) and an anti-collision
pass (SPEC.md §6) that detects and remediates accidental Rule B/C
collisions in unseeded data.
