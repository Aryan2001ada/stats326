# SPEC.md — B1: Exceptions & Efficiency Suite

**Module:** B1 · **Status:** Draft v0.4 · **Last updated:** 2026-07-11

## Purpose

Synthetic procure-to-pay (P2P) and point-of-sale dataset for a generic NZ retail/FMCG business, seeded with 50 known exceptions across four fault categories. A DuckDB + dbt pipeline detects these exceptions via rule-based logic; a Power BI dashboard operates as a reviewer workflow tool (queue, aging, dollar-at-risk, clearance tracking). Headline metric: precision/recall of each detection rule against the seeded ground truth.

---

## 1. Source Schemas

Six source tables. `purchase_orders` and `goods_receipts` are new additions required to support a genuine three-way match — the three tables named in the original brief (`pos_sales`, `supplier_invoices`, `gl_extract`) don't contain a purchase order or a goods-receipt record, and a three-way match needs both. `exception_resolutions` (§1.6) is a further addition: without it, clearance dates, owners, and status have no data source at all.

### 1.1 `purchase_orders`
| Field | Type | Notes |
|---|---|---|
| po_id | string | `PO-2026-000001` — repeats across a PO's lines, not unique alone |
| po_line_id | string PK | one row per PO line; unique grain |
| po_date | date | |
| supplier_id | string | `SUP-0001` style — no separate supplier master table in scope |
| store_id | string | ordering location |
| sku | string | |
| product_desc | string | |
| qty_ordered | integer | |
| unit_price_ordered | decimal(10,2) | NZD, ex-GST |
| po_status | enum | open / closed / cancelled |
| buyer_id | string | |
| expected_delivery_date | date | |

### 1.2 `goods_receipts`
| Field | Type | Notes |
|---|---|---|
| grn_id | string PK | |
| po_id | string FK | → `purchase_orders.po_id` |
| po_line_id | string FK | |
| grn_date | date | |
| sku | string | |
| qty_received | integer | |
| store_id | string | receiving location |
| received_by | string | |

### 1.3 `supplier_invoices`
| Field | Type | Notes |
|---|---|---|
| invoice_id | string | repeats across an invoice's lines, not unique alone |
| invoice_line_id | string PK | unique grain; this is the ground-truth join key (§2.3) |
| invoice_date | date | |
| supplier_id | string | |
| po_id | string FK, nullable | NULL/invalid → orphaned-reference candidate |
| po_line_id | string FK, nullable | |
| sku | string | |
| qty_invoiced | integer | |
| unit_price_invoiced | decimal(10,2) | NZD, ex-GST |
| gst_amount | decimal(10,2) | 15% |
| total_incl_gst | decimal(10,2) | header-level total, repeated on every line of the invoice — Rule C (§3.4) matches on this, not a line amount |
| due_date | date | |

### 1.4 `gl_extract`
| Field | Type | Notes |
|---|---|---|
| gl_entry_id | string PK | |
| posting_date | date | |
| period | string | accounting period, `2026-06` |
| account_code | string | |
| account_name | string | |
| cost_centre | string | |
| debit_amount | decimal(10,2) | |
| credit_amount | decimal(10,2) | |
| source_doc_type | enum | AP_INVOICE / PAYMENT / ACCRUAL / MANUAL_JE |
| source_doc_id | string FK, nullable | → `supplier_invoices.invoice_id` where `source_doc_type = AP_INVOICE` |

### 1.5 `pos_sales`
| Field | Type | Notes |
|---|---|---|
| transaction_id | string PK | |
| transaction_datetime | datetime | |
| store_id | string | |
| sku | string | |
| qty_sold | integer | |
| unit_price_sold | decimal(10,2) | NZD, incl. GST |
| total_incl_gst | decimal(10,2) | |
| payment_method | enum | eftpos / cash / credit |

**Role note:** `pos_sales` doesn't feed the three-way match — it grounds the synthetic business in real retail activity and is the natural join point if a later session extends B1 into margin/shrinkage analysis. It's in scope here because the brief calls for it explicitly, not because the current fault taxonomy touches it.

### 1.6 `exception_resolutions`
| Field | Type | Notes |
|---|---|---|
| exception_key | string | grain matches ground truth (§2.3): `invoice_line_id`, or `gl_entry_id` for GL-side orphans |
| owner | string | reviewer/queue assigned to this exception |
| cleared_date | date, nullable | NULL = still open as of report date |

Emitted by the generator alongside `ground_truth_faults.csv`, with a subset of rows left open (`cleared_date` NULL) so the clearance-trend page (§5.2) and aging (§3.6) have something real to show. This is the sole source for owner and clearance status — dbt joins it in, it doesn't derive it (§5.4).

---

## 2. Fault Taxonomy (Ground Truth)

### 2.1 Summary — 50 seeded faults

| Fault type | Count | Share | Lives primarily in |
|---|---|---|---|
| Cut-off timing | 16 | 32% | `supplier_invoices` ↔ `gl_extract` |
| Tolerance / price variance | 14 | 28% | `supplier_invoices` ↔ `purchase_orders` |
| Duplicate invoice | 12 | 24% | `supplier_invoices` |
| Orphaned reference | 8 | 16% | `supplier_invoices` / `gl_extract` / `goods_receipts` ↔ `purchase_orders` |

**Orphaned-reference sub-type split** *(generator convention, not mandated by this table — promoted from CLAUDE.md in v0.3, §9)*: of the 8 seeded orphaned-reference faults, `src/generate.py` injects 3 as bad `po_id` (invoice references a PO that doesn't resolve), 3 as "PO with no GRN before invoicing" (§3.2, second bullet), and 2 as GL-side (`gl_extract.source_doc_id` doesn't resolve, §3.2 third bullet — ground-truth grain `gl_entry_id` per §2.3).

### 2.2 Design rationale *(→ carries into README trade-off notes)*

Real exception populations don't distribute evenly, and an even split across categories is usually a sign the generator wasn't designed with an actual process in mind. This skew reflects how each fault type behaves in a real close cycle: cut-off timing is the single most common reconciling-item type in any period-end close, so it gets the largest share. Price/tolerance variances are routine and high-volume, so they're next. Duplicate invoices are a well-known AP leakage category, but they're rarely the majority of what gets flagged. Orphaned references are the rarest — but each one usually signals an actual process break rather than noise, which is also why that category gets the tightest recall target in Section 4 rather than the loosest.

### 2.3 Fault definitions

- **Cut-off timing** — the invoice/GRN falls in accounting period *N* but is posted to GL in period *N±1*, straddling a period-end boundary.
- **Tolerance / price variance** — `unit_price_invoiced` diverges from `unit_price_ordered` beyond the Section 3.3 tolerance.
- **Duplicate invoice** — a near-duplicate `supplier_invoices` row: same supplier, materially the same amount, close invoice date, different `invoice_id`.
- **Orphaned reference** — a broken foreign key: an invoice with no valid PO, a PO with no GRN before invoicing, or a GL entry with no matching invoice.

Ground truth for all 50 lives in `data/ground_truth_faults.csv` (record id → fault type → subtype), generated at data-creation time and held out of the dbt project entirely — no rule or model reads it. It's used only downstream, by the scoring script, never by detection logic.

**Grain convention:** `record id` is `invoice_line_id` for every fault type, except GL-side orphaned references (a `gl_extract` row whose `source_doc_id` doesn't resolve, §3.2) — those use `gl_entry_id` instead, since there's no invoice line to anchor to when the break is on the GL side.

### 2.4 Ground-truth classes (gate v0.4)

`ground_truth_faults.csv` carries a `class` column: `seeded` | `boundary_control` | `blind_spot`. Only `class="seeded"` is a fault; the other two exist to prove the rules behave correctly at and beyond their own edges.

- **`seeded`** — the 50 faults in §2.1. This is what §4.2's recall targets count against.
- **`boundary_control`** — 8 rows, 2 per rule, seeded deliberately *just outside* that rule's threshold, so a correctly-implemented rule stays silent on them. A boundary control is a true negative on purpose, not a fault:
  - **Rule B** — one invoice at 1.8% price variance (under the 2% threshold), one at $18 dollar variance (under the $20 floor)
  - **Rule C** — one pair 17 days apart with a matching amount (outside the 15-day window), one pair within the day window but $1.50 apart (outside the $1 window)
  - **Rule D** — two invoices dated the last day of their accounting period, correctly posted in that same period — the classic cutoff-risk moment, handled right
  - **Rule A** — two invoices where the GRN and the invoice share the same date — "as of the invoice date" (§3.2) includes same-day
- **`blind_spot`** — 3 rows, genuine anomalies the rules miss *by design*, not by bug:
  - a duplicate invoice 20 days apart — genuinely a duplicate, outside Rule C's 15-day window
  - a 15% price variance on a low-value line, whose dollar variance still lands under Rule B's $20 floor — the exact low-value trade-off §3.3 already documents, made concrete
  - an invoice mis-keyed to a real but *wrong* `po_line_id` — the reference resolves cleanly, so Rule A's existence-only check (§3.2) can't tell it's the wrong PO

Neither `boundary_control` nor `blind_spot` rows get an `exception_resolutions` row (§1.6): a boundary control was never flagged (nothing to clear), and a blind spot's whole point is that no automated exception was ever raised for it either.

---

## 3. Exception Rule Definitions

### 3.1 Three-way match — overview

Three-way match validates that PO, GRN, and Invoice agree on existence, quantity, and price for each PO line. Two of its failure modes map onto this project's fault taxonomy (orphaned reference, price variance); a third (quantity mismatch) is implemented as a defensive check but isn't seeded or scored, to keep the fault budget at the agreed 50.

### 3.2 Rule A — Orphaned Reference
Flags when any of:
- `supplier_invoices.po_id` doesn't resolve to a `purchase_orders` row
- a resolvable PO has no `goods_receipts` row as of the invoice date (billed before or without a receipt)
- a `gl_extract` row with `source_doc_type = AP_INVOICE` has a `source_doc_id` that doesn't resolve to `supplier_invoices`

### 3.3 Rule B — Price Tolerance Breach
Flags when **both** conditions hold:
- `|unit_price_invoiced − unit_price_ordered| / unit_price_ordered > 2%`, **and**
- the resulting line-level dollar variance exceeds **$20 NZD**

Combined %-and-$ threshold rather than either alone: a %-only rule flags cents-level rounding noise on low-value lines; a $-only rule misses genuine variances on low-value lines while over-flagging trivial ones on high-value lines. Both conditions have to hold before it counts.

### 3.4 Rule C — Duplicate Invoice
Flags a pair of `supplier_invoices` rows where: same `supplier_id`, `total_incl_gst` within $1, `invoice_date` within a 15-day window, different `invoice_id`.

**Pair convention:** the 12 seeded duplicates are 12 pairs (24 rows total) — each pair is one legitimate original plus one injected copy, and ground truth marks only the injected copy as the seeded row. Within a matched pair, Rule C designates the later row (by `invoice_date`, ties broken by `invoice_id`) as the exception and leaves the earlier row unflagged — a keep-first convention, applied mechanically regardless of which row the generator actually injected. Without it, a correctly-matched legitimate pair still produces one unavoidable false positive (the untouched twin), capping duplicate precision near 50% even with a perfect matching rule. Scoring convention for this rule is in §4.4.

### 3.5 Rule D — Cut-off Timing Breach
Flags when the accounting period implied by `invoice_date` (or `grn_date`) doesn't match `gl_extract.period` for the linked posting.

### 3.6 Aging buckets
0–30 / 31–60 / 61–90 / 90+ days, measured from `invoice_date` to `exception_resolutions.cleared_date` (or to report date, if still open — i.e. `cleared_date IS NULL`).

---

## 4. Acceptance Thresholds

### 4.1 Design philosophy
This system feeds a human review queue. A queue that's mostly false alarms gets ignored — a documented failure mode in AP controls — so precision is the default bias. But not uniformly: the four fault types carry different consequences for a miss, so the target is tiered by category rather than flat.

### 4.2 Tiered targets

| Fault type | Precision target | Recall target | Why |
|---|---|---|---|
| Duplicate invoice | ≥ 80% | 12/12 | real cash leakage — a miss is an actual overpayment, worth tolerating noise to avoid |
| Orphaned reference | ≥ 85% | 8/8 | rare, but each one usually signals an actual process break |
| Tolerance / price variance | ≥ 90% | ≥ 12/14 | high-volume and routine — keep the queue credible |
| Cut-off timing | ≥ 95% | ≥ 12/16 | mostly immaterial reporting noise — minimize false alarms |

*Recall targets are stated as raw counts, not percentages — at these n's (8–16), a % target quantizes to a handful of achievable values (e.g. ≥95% of 12 is only satisfiable at exactly 12/12; 11/12 = 91.7% fails it), so the count is the honest version of the same target. Precision targets stay as percentages since their denominator — total flags raised — isn't fixed in advance.*

*Recall denominators count `class="seeded"` records only (§2.4). The 3 blind spots are, by design, unreachable by any rule, so counting them against recall would make the targets structurally unachievable rather than a meaningful gate — they're reported separately as known limitations (§4.4), not folded into the miss count.*

### 4.3 Blended headline target
Weighted by fault-type share: **precision ≈ 88%, recall ≈ 86%**. This is the number for the dashboard KPI card and the README's one validation metric — but the per-category table above is the one worth defending in an interview. The blended figure alone would hide that duplicates and cut-off are deliberately tuned in opposite directions.

### 4.4 Scoring methodology
Precision/recall computed per rule against `ground_truth_faults.csv`: precision = TP ÷ (TP + FP) among that rule's flags; recall = TP ÷ (TP + FN) among that fault type's `class="seeded"` records (§2.4) — blind spots are excluded from the recall denominator entirely, not counted as misses. Ground truth is never joined into rule logic — only into the scoring script, which lives outside the dbt project (`/src/scoring` or equivalent) to keep the detection layer honest.

**Duplicate-pair exception (Rule C):** the designated exception from a matched pair (§3.4, the later row) counts as a TP if the pair it belongs to contains a seeded row — not only if the designated row is itself the exact seeded row. This avoids penalizing the rule on the rare case where its later-row heuristic and the generator's injected-row choice don't line up, while still requiring the match to be a real seeded pair rather than a coincidental similarity.

**Exclusion:** the unseeded quantity-mismatch check (§3.1) is excluded from precision/recall entirely — it has no ground-truth target and doesn't enter any rule's metrics, blended or otherwise.

**Controls-falsely-flagged (gate v0.4):** for each rule, the scoring script reports how many of that rule's `class="boundary_control"` rows (§2.4) it incorrectly flagged. A correctly-implemented rule flags zero of them — any nonzero count is a precision problem the blended/per-rule numbers alone wouldn't surface, since a boundary control sits exactly where a rule is most likely to be off-by-one.

**Known-limitations table (gate v0.4):** the scoring script's output includes a table of the 3 `class="blind_spot"` rows (§2.4) — rule, what was missed, and why — so the headline precision/recall figure is never presented without the caveat of what it structurally can't see.

---

## 5. Dashboard Requirements (Workflow Tool)

### 5.1 Personas
- **AP reviewer** — works the queue, clears or escalates individual exceptions
- **Controller/manager** — monitors aging, dollar-at-risk, and clearance trend at a portfolio level

### 5.2 Pages
1. **Overview** — dollar-at-risk by category, aging distribution, open vs. cleared trend
2. **Reviewer queue** — filterable/sortable table: exception id, category, $ at risk, age, owner, status; drill-through to source records
3. **Clearance trend** — opened vs. cleared per period, rolling open balance

### 5.3 Core measures
- `Dollar at Risk` — duplicates & orphaned: full invoice amount; tolerance: `|variance| × qty`; cut-off: the GL amount potentially mis-stated in the wrong period (a misstatement risk, not a cash-leakage risk — worth keeping visually distinct on the dashboard)
- `Aging Bucket` — per §3.6
- `Clearance Rate` — cleared ÷ (cleared + open), trended by period

### 5.4 Owner assignment
Owner and clearance status come from `exception_resolutions` (§1.6), joined into the exceptions mart during the dbt conformed layer — not computed from category/$ alone, and not editable inside Power BI. Power BI has no native write-back, so both fields are precomputed values the dashboard filters and displays, not something a reviewer edits live inside the report. Flagging this now so it's a stated trade-off in the README rather than a surprise mid-build; a truly editable live workflow would need Power Apps or an external status table, out of scope for B1.

---

## 6. Assumptions & Trade-offs *(carry into README)*

- Business context: generic NZ retail/FMCG (POS-driven), not a specific named company
- Data volume: ~1 quarter of activity, low-thousands of transactions per table — enough for 50 faults to read as a realistic sub-2% error rate, not a toy dataset. Exact row counts, this generator run (gate v0.4): `purchase_orders` 1,098 · `goods_receipts` 1,042 · `supplier_invoices` 983 · `gl_extract` 1,756 · `pos_sales` 4,500 · `exception_resolutions` 50 · `ground_truth_faults` 61 (50 `seeded` + 8 `boundary_control` + 3 `blind_spot`, §2.4). Full breakdown printed by the generator and written to `output/generation_summary.txt` on every run.
- 15% GST throughout, NZD currency
- Three-way match required adding `purchase_orders` + `goods_receipts`, and clearance tracking required adding `exception_resolutions` — six source schemas total, not the three originally listed, plus `pos_sales` which sits outside the match itself
- Tolerance and duplicate-window thresholds (2% / $20, $1 / 15-day) are first-pass estimates — worth sanity-checking against the actual generated distribution once data exists, and tuning if seeded faults don't cleanly separate from normal noise at these settings
- Generator anti-collision constraint: normal (unseeded) data must not accidentally satisfy Rule A, B, C, or D's criteria, and every invoice's `qty_invoiced` must equal both its PO's `qty_ordered` and its GRN's `qty_received` (the unseeded quantity-mismatch check, §3.1) *(scope extended to all four rules + qty-equality in gate v0.4, §10 — originally B/C only)*. Recurring similar-amount invoices within a 15-day window are common in FMCG, ordinary price variation could trip Rule B's tolerance test, and a boundary control (§2.4) deliberately sits closer to a threshold than anything else in the dataset. The generator either prevents these collisions outright or counts and reports them; without that, measured precision reflects generator luck rather than rule quality
- Quantity-mismatch is implemented as a defensive three-way-match check but isn't seeded or scored, to hold the fault budget at 50
- **Single-line-invoice constraint** *(generator convention, promoted from CLAUDE.md in v0.3, §9)*: the current generator (`src/generate.py`) writes every `supplier_invoices` row as its own single-line invoice — `invoice_id` is 1:1 with `invoice_line_id`. The header-total-repeated-per-line behavior (§1.3) is real per this spec but only becomes observable once an invoice has more than one line; none exist in the generated data yet. A future session adding multi-line invoices must re-verify Rule C (§3.4) still matches on the header total, not a line amount, once that assumption no longer holds

## 7. Open Items for Next Session
- Scoring script (`/src/scoring` or equivalent): precision/recall per rule against `ground_truth_faults.csv` (`class="seeded"` only for recall, §4.4), plus the controls-falsely-flagged report and known-limitations table added in gate v0.4 (§4.4)
- Power BI dashboard (§5): not started
- Multi-line invoices: still not generated (§6's single-line-invoice constraint) — if a future session adds them, re-verify Rule C (§3.4) still matches on the header total, not a line amount

*Closed out as of gate v0.4: dbt project layout and the fault-injection approach were both resolved, differently than originally envisioned here — faults are seeded directly in `src/generate.py`, and the six source tables are read into DuckDB straight off `/data/*.csv` via `read_csv_auto` (no seed/build injection step). Exact row counts now live in §6.*

---

## 8. Change Log — v0.1 → v0.2

| # | Finding | Edit | Section(s) |
|---|---|---|---|
| 1 | No data source for clearance — §3.6 ages to a clearance date, §5.2 needs owner/status, page 3 needs opened-vs-cleared, but no schema produced any of it | Added `exception_resolutions` as a sixth generator-emitted source (exception_key → owner → cleared_date, subset left open); aging and owner assignment repointed to it; schema count updated | §1 intro, §1.6 (new), §3.6, §5.4, §6 |
| 2 | Duplicate-pair scoring convention undefined — pair-matching logic would flag both members of a legitimate pair, capping precision near 50% | Defined 12 seeded duplicates as 12 pairs (24 rows); ground truth marks only the injected row; Rule C designates the later row as the exception (keep-first); scoring counts a flag as TP if its pair contains a seeded row | §3.4, §4.4 |
| 3 | Ground-truth grain undefined for relational faults (cut-off spans two tables, orphans span three) | `record id` = `invoice_line_id` for every fault type except GL-side orphaned references, which use `gl_entry_id` | §2.3 |
| 4 | `po_id` / `invoice_id` listed as PK but table is one-row-per-line, so neither is unique; `total_incl_gst` line-vs-header undefined | `po_line_id` / `invoice_line_id` declared the true PKs (`po_id` / `invoice_id` noted as repeating); `total_incl_gst` declared header-level, repeated per line | §1.1, §1.3 |
| 5 | Recall targets as percentages quantize to a handful of values at n = 8–16, leaving the gate arguable | Restated as absolute counts: duplicates 12/12, orphaned 8/8, tolerance ≥12/14, cut-off ≥12/16 | §4.2 |
| 6 | No constraint preventing normal data from accidentally satisfying Rule B/C, which would make precision measure generator luck | Added generator anti-collision requirement: prevent collisions outright, or count and report them | §6 |
| 7 | Whether the unseeded qty-mismatch check enters any metric was implicit, not stated | Added explicit exclusion from precision/recall, blended or per-rule | §4.4 |
| 8 | `period_posted` on `supplier_invoices` duplicates `gl_extract.period` and is unused by Rule D as specified | Dropped the field | §1.3 |

---

## 9. Change Log — v0.2 → v0.3

| # | Finding | Edit | Section(s) |
|---|---|---|---|
| 1 | Single-line-invoice constraint and the orphaned-reference sub-type split (3/3/2) were generator-only conventions documented in CLAUDE.md, invisible from SPEC.md itself — a reader of the spec alone couldn't reconstruct what the generator actually produces | Promoted both into SPEC.md; CLAUDE.md now points here instead of restating them | §2.1, §6 |

---

## 10. Change Log — v0.3 → v0.4

| # | Finding | Edit | Section(s) |
|---|---|---|---|
| 1 | Ground truth had no way to distinguish a seeded fault from a deliberately-constructed non-fault (a threshold near-miss) or a fault the rules structurally can't see — every row in `ground_truth_faults.csv` looked equally "real," so nothing could verify a rule stays silent where it should, or document where it's known to be blind | Added a `class` column (`seeded` / `boundary_control` / `blind_spot`); seeded 8 boundary controls (2 per rule, just outside each threshold) and 3 blind spots (genuine misses by design); neither new class gets an `exception_resolutions` row | §2.4 (new), §1.6 |
| 2 | §4.2's recall targets and §4.4's methodology didn't say whether the new blind-spot class counts against recall — left as-is, it would make the recall targets structurally unachievable | Recall denominators scoped to `class="seeded"` only; blind spots explicitly excluded | §4.2, §4.4 |
| 3 | No mechanism for a boundary control to prove it's actually silent, or for a blind spot to be presented as a stated limitation rather than a silent gap | Added scoring requirements: controls-falsely-flagged count per rule, and a known-limitations table for the 3 blind spots | §4.4 |
| 4 | Generator anti-collision constraint (§6) only covered Rule B and Rule C — Rule A, Rule D, and the unseeded quantity-mismatch check had no equivalent guarantee | Extended to all four rules plus qty-equality (`qty_invoiced == qty_ordered == qty_received` everywhere) | §6 |
| 5 | §1.1's `po_id` example used `PO-2025-000001`, inconsistent with the `2026` year used everywhere else in the generated data and in CLAUDE.md's ID convention | Fixed to `PO-2026-000001` | §1.1 |
| 6 | §7's open items were stale — dbt layout and the fault-injection approach are both done (resolved differently than originally envisioned: faults are seeded directly in `generate.py`, source tables read into DuckDB via `read_csv_auto`, no seed/build step) | Refreshed to the three items actually still open: scoring script, dashboard, multi-line invoices | §7 |
| 7 | §6 stated data volume only qualitatively ("low-thousands of transactions per table") | Added exact row counts from the current generator run | §6 |
