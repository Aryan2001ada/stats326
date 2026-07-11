# HANDOFF.md

Read this first, before SPEC.md or the code. Updated at every stop-at-
review point (CLAUDE.md → Agent behavior rules). Most recent session at
the top.

---

## Session: SPEC.md v0.4 gate — ground-truth classes, firewall, extended assertions

**What changed:**
- `ground_truth_faults.csv` gains a `class` column (`seeded` /
  `boundary_control` / `blind_spot`, SPEC.md §2.4, new). 50 `seeded` rows
  unchanged in count/shape. Added 8 `boundary_control` rows (2 per rule,
  just outside each threshold: Rule B at 1.8% pct / $18 dollar, Rule C at
  17 days / $1.50, Rule D at period-end correctly-posted, Rule A at
  same-day GRN+invoice) and 3 `blind_spot` rows (Rule C duplicate 20 days
  apart, Rule B high-pct-low-value under the $20 floor, Rule A valid-but-
  wrong `po_line_id`). Neither new class gets an `exception_resolutions`
  row (`add_ground_truth()` now takes a `cls` param, defaults to
  `"seeded"`, only emits a resolution row for that default).
- Generator anti-collision checks extended from B/C only to all four
  rules plus quantity-equality: `check_rule_a_collisions`,
  `check_rule_d_collisions`, `check_qty_equality` (SPEC.md §6, CLAUDE.md).
  Boundary controls fall through these same scans for free (they're
  excluded from every seeded-fault set, so a nonzero count would mean one
  of them accidentally trips its own rule).
- Fixed a latent crash risk: `known_duplicate_pair_ids()` parsed every
  `fault_type="duplicate_invoice"` row's `detail` string looking for
  `"duplicate of "` — the new boundary-control/blind-spot duplicate rows
  use a different detail format and would have thrown `IndexError` the
  first time one existed. Scoped to `class="seeded"` rows only, which was
  always the function's actual intent (the 12 designated pairs).
- dbt firewall made explicit and verified: the four rule models
  (`rule_a`..`rule_d`) never reference `exception_resolutions` — grep
  confirms the only hit across `models/marts/exceptions/*.sql` is inside
  `fct_exceptions.sql`. That join is a **LEFT JOIN** (unchanged type,
  now documented as deliberate), with `owner`/`status` explicitly
  `coalesce()`d (`'unassigned'` / `'open'`) instead of relying on
  implicit NULL-propagation through the status `CASE`, so a rule that
  ever flags something with no resolution row stays visible rather than
  vanishing behind an INNER JOIN or a silent NULL.
- CLAUDE.md: trimmed the dated "Compliance check (this gate)" paragraph
  from the v0.3 entry into a normal timeless statement; added the
  "Rule/resolution firewall" subsection; added a `## dbt conventions`
  section (explicit-cast staging convention, with the two read_csv_auto
  bugs from last session as the worked examples); extended
  "Verification" to two commands (generator, dbt build).
- SPEC.md → v0.4: new §2.4 (ground-truth classes), §4.2/§4.4 updated
  (recall counts `class="seeded"` only; scoring must report controls-
  falsely-flagged per rule and a known-limitations table for the 3 blind
  spots), §6 extended (anti-collision scope, exact row counts for this
  run), §7 refreshed (dbt/injection items closed out, three real open
  items left), §1.1 typo fix (`PO-2025-...` → `PO-2026-...`), new §10
  change log.

**What was verified:**
- `python3 src/generate.py`: exit 0, all checks (fault counts, classes,
  Rules A/B/C/D anti-collision, qty-equality) report 0/clean on the
  first attempt — no iteration needed.
- Determinism re-confirmed the hard way: an early `wc -l` vs. the
  generator's own row-count print appeared to disagree by exactly 1 per
  file, which looked like a first-run-vs-rerun non-determinism bug. It
  wasn't — `wc -l` counts the CSV header line, the generator's own count
  is data rows only; 4 independent fresh-process reruns were byte-
  identical. Worth remembering before chasing a phantom bug like this
  again.
- `git diff data/` after regenerating is large (touches nearly every
  file) — expected, not a regression: reserving 11 more lines for
  boundary controls/blind spots shifts the shared RNG stream's downstream
  allocation of which specific lines land in which pool (every count
  stays exactly the same: 16/14/12/8/50). Confirmed via the anti-
  collision checks and dbt build, not just by eyeballing the diff.
- `dbt build`: `PASS=68 WARN=0 ERROR=0`, first attempt.
- Directly queried `fct_exceptions`: still exactly 50 rows, still exactly
  8/14/12/16 by rule — confirms none of the 8 boundary controls leaked
  into the detection layer's output.
- `dbt docs generate` and `print_exceptions_summary.py` both re-ran
  clean.

**What's still open (SPEC.md §7, unchanged in substance):**
- Scoring script (`/src/scoring`) — now has more to do than before:
  precision/recall against `class="seeded"` only, plus the two new
  gate-v0.4 requirements (controls-falsely-flagged per rule,
  known-limitations table for the 3 blind spots). Still the only place
  ground truth may be read.
- Power BI dashboard (SPEC.md §5) — not started.
- Multi-line invoices — still not generated; unchanged caveat from last
  session (Rule C's header-total handling needs re-verification if this
  changes).

**Not done, by explicit instruction:** the scoring script itself. This
gate stops before it.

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
