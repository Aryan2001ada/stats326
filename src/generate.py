#!/usr/bin/env python3
"""Generate B1 source tables + ground truth per SPEC.md §1-2.

Deterministic (fixed seed), stdlib only. See CLAUDE.md for conventions.
Faults are injected inline as each table is built, and ground truth is
appended at the moment of injection — never reverse-engineered afterward.
"""

from __future__ import annotations

import calendar
import csv
import random
from dataclasses import dataclass, fields, asdict
from datetime import date, datetime, timedelta
from pathlib import Path

SEED = 20260711
RNG = random.Random(SEED)

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
OUTPUT_DIR = REPO_ROOT / "output"

QUARTER_START = date(2026, 4, 1)
QUARTER_END = date(2026, 6, 30)
REPORT_DATE = date(2026, 7, 15)  # hardcoded, not datetime.now() -- see CLAUDE.md

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

SUPPLIERS = [f"SUP-{i:04d}" for i in range(1, 26)]
STORES = [f"STR-{i:02d}" for i in range(1, 9)]
BUYERS = [f"BYR-{i:02d}" for i in range(1, 7)]
RECEIVERS = ["J. Ahmed", "M. Ngata", "S. Patel", "L. Wilson",
             "K. Chen", "R. Fa'alogo", "T. Singh", "A. Robertson"]
OWNERS = ["AP Queue - Priya", "AP Queue - Marcus", "AP Queue - Aroha", "AP Queue - Wei"]
PAYMENT_METHODS = ["eftpos", "cash", "credit"]

BRANDS = ["Value", "Fresh Farm", "Golden", "Homebrand", "Premium Select",
          "Farmhouse", "Pure", "Original", "Daily", "Harvest"]

CATEGORIES = [
    ("Full Cream Milk 2L", 3.50, 5.50), ("Trim Milk 2L", 3.40, 5.40),
    ("White Bread 700g", 2.50, 4.50), ("Wholemeal Bread 700g", 2.80, 4.80),
    ("Free Range Eggs 12pk", 6.00, 9.50), ("Butter 500g", 5.50, 8.50),
    ("Tasty Cheese Block 1kg", 11.00, 16.00), ("Cornflakes 500g", 4.00, 6.50),
    ("Rolled Oats 1kg", 3.50, 6.00), ("Basmati Rice 1kg", 3.50, 7.00),
    ("Penne Pasta 500g", 1.80, 3.20), ("Ground Coffee 200g", 8.00, 14.00),
    ("Tea Bags 100pk", 5.00, 8.50), ("Cola 1.5L", 2.80, 4.20),
    ("Orange Juice 2L", 4.50, 6.50), ("Potato Chips 150g", 3.20, 4.80),
    ("Chocolate Block 200g", 3.50, 6.00), ("Toilet Paper 12pk", 9.00, 14.00),
    ("Dish Soap 500ml", 2.50, 4.50), ("Laundry Powder 1kg", 9.00, 15.00),
    ("Shampoo 400ml", 6.00, 11.00), ("Toothpaste 100g", 3.00, 5.50),
    ("Frozen Pizza 400g", 6.00, 9.50), ("Ice Cream 2L", 6.50, 10.50),
    ("Frozen Mixed Veg 1kg", 3.50, 5.50), ("Canned Tomatoes 400g", 1.20, 2.20),
    ("Baked Beans 420g", 1.50, 2.80), ("Peanut Butter 375g", 4.00, 6.50),
    ("Jam 375g", 3.50, 5.50), ("Honey 500g", 7.00, 12.00),
    ("Muesli Bars 6pk", 3.50, 5.50), ("Instant Noodles 5pk", 2.00, 3.50),
    ("Soft Drink Multipack 10x330ml", 8.00, 12.00), ("Bottled Water 1.5L", 1.50, 2.80),
    ("Beer 6-pack 330ml", 12.00, 18.00), ("Wine 750ml", 12.00, 22.00),
    ("Paper Towels 4pk", 6.00, 10.00), ("Hand Soap 250ml", 2.50, 4.50),
    ("Deodorant 150ml", 5.00, 8.50), ("Nappies 40pk", 18.00, 26.00),
]


@dataclass
class Sku:
    sku: str
    product_desc: str
    base_price: float


def build_skus() -> list[Sku]:
    skus = []
    seq = 1
    for cat_name, lo, hi in CATEGORIES:
        for brand in RNG.sample(BRANDS, k=4):
            skus.append(Sku(
                sku=f"SKU-{seq:05d}",
                product_desc=f"{brand} {cat_name}",
                base_price=round(RNG.uniform(lo, hi), 2),
            ))
            seq += 1
    return skus


SKUS = build_skus()

# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------


def period_of(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def last_day_of_month(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def clamp_to_same_month(base: date, target: date) -> date:
    """Pull target back inside base's month, so period_of stays equal."""
    first = date(base.year, base.month, 1)
    last = last_day_of_month(base)
    if target < first:
        return first
    if target > last:
        return last
    return target


def cutoff_posting_date(invoice_date: date, direction: int) -> date:
    """direction=+1 -> post a few days into next period; -1 -> a few days
    before end of prior period. Guarantees period differs by exactly one
    month from invoice_date's period (SPEC §2.3 cut-off definition)."""
    if direction == 1:
        first_next = add_months(date(invoice_date.year, invoice_date.month, 1), 1)
        return first_next + timedelta(days=RNG.randint(0, 4))
    first_this = date(invoice_date.year, invoice_date.month, 1)
    last_prev = first_this - timedelta(days=1)
    return last_prev - timedelta(days=RNG.randint(0, 4))


# ---------------------------------------------------------------------------
# Output row shapes
# ---------------------------------------------------------------------------


@dataclass
class PurchaseOrderRow:
    po_id: str
    po_line_id: str
    po_date: str
    supplier_id: str
    store_id: str
    sku: str
    product_desc: str
    qty_ordered: int
    unit_price_ordered: float
    po_status: str
    buyer_id: str
    expected_delivery_date: str


@dataclass
class GoodsReceiptRow:
    grn_id: str
    po_id: str
    po_line_id: str
    grn_date: str
    sku: str
    qty_received: int
    store_id: str
    received_by: str


@dataclass
class SupplierInvoiceRow:
    invoice_id: str
    invoice_line_id: str
    invoice_date: str
    supplier_id: str
    po_id: str
    po_line_id: str
    sku: str
    qty_invoiced: int
    unit_price_invoiced: float
    gst_amount: float
    total_incl_gst: float
    due_date: str


@dataclass
class GlExtractRow:
    gl_entry_id: str
    posting_date: str
    period: str
    account_code: str
    account_name: str
    cost_centre: str
    debit_amount: float
    credit_amount: float
    source_doc_type: str
    source_doc_id: str


@dataclass
class PosSaleRow:
    transaction_id: str
    transaction_datetime: str
    store_id: str
    sku: str
    qty_sold: int
    unit_price_sold: float
    total_incl_gst: float
    payment_method: str


@dataclass
class ExceptionResolutionRow:
    exception_key: str
    owner: str
    cleared_date: str


@dataclass
class GroundTruthRow:
    record_id: str
    fault_type: str
    subtype: str
    cls: str  # CSV column is named "class" -- see write_csv's rename param
    supplier_id: str
    amount: float
    detail: str


# ---------------------------------------------------------------------------
# 1. Purchase orders
# ---------------------------------------------------------------------------

N_PO_HEADERS = 440
CANCEL_RATE = 0.03

po_rows: list[PurchaseOrderRow] = []
po_lookup: dict[str, dict] = {}  # po_line_id -> working attrs
po_status_by_line: dict[str, str] = {}
active_line_ids: list[str] = []
po_seq = 0

for _ in range(N_PO_HEADERS):
    po_seq += 1
    po_id = f"PO-2026-{po_seq:06d}"
    po_date = QUARTER_START + timedelta(days=RNG.randint(0, 85))
    supplier_id = RNG.choice(SUPPLIERS)
    store_id = RNG.choice(STORES)
    buyer_id = RNG.choice(BUYERS)
    expected_delivery_date = po_date + timedelta(days=RNG.randint(3, 14))
    cancelled = RNG.random() < CANCEL_RATE
    n_lines = RNG.randint(1, 4)
    line_skus = RNG.sample(SKUS, k=min(n_lines, len(SKUS)))

    for line_idx, sku in enumerate(line_skus, start=1):
        po_line_id = f"{po_id}-L{line_idx:02d}"
        qty_ordered = RNG.randint(5, 300)
        unit_price_ordered = round(sku.base_price * RNG.uniform(0.97, 1.03), 2)
        status = "cancelled" if cancelled else "open"  # 'closed'/'open' finalized below

        po_lookup[po_line_id] = dict(
            po_id=po_id, po_date=po_date, supplier_id=supplier_id,
            store_id=store_id, sku=sku.sku, product_desc=sku.product_desc,
            qty_ordered=qty_ordered, unit_price_ordered=unit_price_ordered,
            buyer_id=buyer_id, expected_delivery_date=expected_delivery_date,
        )
        po_status_by_line[po_line_id] = status
        if not cancelled:
            active_line_ids.append(po_line_id)

RNG.shuffle(active_line_ids)

# ---------------------------------------------------------------------------
# 2. Reserve fault pools (SPEC §2.1: 16 / 14 / 12 / 8 = 50 seeded, plus
# gate v0.4's 8 boundary controls + 3 blind spots -- SPEC §2.4)
# ---------------------------------------------------------------------------


def pop_matching(predicate, n: int) -> list[str]:
    """Pull n lines satisfying predicate out of active_line_ids by direct
    removal. Must run before `pool = iter(active_line_ids)` below -- an
    iterator over a list breaks if the list is mutated mid-iteration."""
    picked = []
    i = 0
    while i < len(active_line_ids) and len(picked) < n:
        if predicate(active_line_ids[i]):
            picked.append(active_line_ids.pop(i))
        else:
            i += 1
    if len(picked) < n:
        raise ValueError(f"pop_matching: only found {len(picked)}/{n} matching lines")
    return picked


def line_value(line_id: str) -> float:
    row = po_lookup[line_id]
    return row["qty_ordered"] * row["unit_price_ordered"]


# Rule B blind spot needs a deliberately low-value line so a large %
# variance still stays under the $20 floor -- Rule B's own documented
# trade-off (SPEC §3.3). Rule B boundary controls need a mid-range value
# so both the 1.8%-pct and $18-dollar probes land safely under threshold.
blind_tolerance_line = pop_matching(lambda l: 20 <= line_value(l) <= 100, 1)[0]
b_boundary_lines = pop_matching(lambda l: 200 <= line_value(l) <= 800, 2)

pool = iter(active_line_ids)


def take(n: int) -> list[str]:
    return [next(pool) for _ in range(n)]


cutoff_lines = take(16)
tolerance_lines = take(14)
orphan_badpo_lines = take(3)
orphan_nogrn_lines = take(3)
duplicate_original_lines = take(12)
c_boundary_lines = take(2)
d_boundary_lines = take(2)
a_boundary_lines = take(2)
blind_dup_line = take(1)[0]
blind_wrongpo_target_line = take(1)[0]

remaining_lines = list(pool)
UNINVOICED_RATE = 0.08
n_uninvoiced = int(len(remaining_lines) * UNINVOICED_RATE)
uninvoiced_lines = set(RNG.sample(remaining_lines, k=n_uninvoiced))
normal_invoiced_lines = [l for l in remaining_lines if l not in uninvoiced_lines]

cutoff_set = set(cutoff_lines)
tolerance_set = set(tolerance_lines)
orphan_nogrn_set = set(orphan_nogrn_lines)

# finalize po_status now that invoicing decisions are known
for line_id in po_status_by_line:
    if po_status_by_line[line_id] == "cancelled":
        continue
    po_status_by_line[line_id] = "open" if line_id in uninvoiced_lines else "closed"

for line_id, row in po_lookup.items():
    po_rows.append(PurchaseOrderRow(
        po_id=row["po_id"], po_line_id=line_id, po_date=row["po_date"].isoformat(),
        supplier_id=row["supplier_id"], store_id=row["store_id"], sku=row["sku"],
        product_desc=row["product_desc"], qty_ordered=row["qty_ordered"],
        unit_price_ordered=row["unit_price_ordered"], po_status=po_status_by_line[line_id],
        buyer_id=row["buyer_id"], expected_delivery_date=row["expected_delivery_date"].isoformat(),
    ))

# ---------------------------------------------------------------------------
# 3. Goods receipts (skip for orphan_nogrn_lines and cancelled lines)
# ---------------------------------------------------------------------------

grn_rows: list[GoodsReceiptRow] = []
grn_date_by_line: dict[str, date] = {}
grn_seq = 0

lines_needing_grn = [l for l in po_lookup if po_status_by_line[l] != "cancelled" and l not in orphan_nogrn_set]
for line_id in lines_needing_grn:
    row = po_lookup[line_id]
    grn_seq += 1
    grn_date = row["expected_delivery_date"] + timedelta(days=RNG.randint(-2, 5))
    grn_date_by_line[line_id] = grn_date
    grn_rows.append(GoodsReceiptRow(
        grn_id=f"GRN-2026-{grn_seq:06d}", po_id=row["po_id"], po_line_id=line_id,
        grn_date=grn_date.isoformat(), sku=row["sku"], qty_received=row["qty_ordered"],
        store_id=row["store_id"], received_by=RNG.choice(RECEIVERS),
    ))

# ---------------------------------------------------------------------------
# 4. Supplier invoices + GL extract (built together; faults injected inline)
# ---------------------------------------------------------------------------

invoice_rows: list[SupplierInvoiceRow] = []
gl_rows: list[GlExtractRow] = []
ground_truth: list[GroundTruthRow] = []
exception_resolutions: list[ExceptionResolutionRow] = []

invoice_seq = 0
gl_seq = 0


def next_invoice_id() -> str:
    global invoice_seq
    invoice_seq += 1
    return f"INV-2026-{invoice_seq:06d}"


def next_gl_id() -> str:
    global gl_seq
    gl_seq += 1
    return f"GLE-2026-{gl_seq:06d}"


def money(x: float) -> float:
    return round(x, 2)


def make_invoice(line_id: str, *, bad_po: bool = False, price_override: float | None = None,
                  invoice_date: date | None = None) -> tuple[SupplierInvoiceRow, float]:
    row = po_lookup[line_id]
    if invoice_date is None:
        if line_id in grn_date_by_line:
            invoice_date = grn_date_by_line[line_id] + timedelta(days=RNG.randint(1, 12))
        else:
            invoice_date = row["po_date"] + timedelta(days=RNG.randint(3, 10))

    qty = row["qty_ordered"]
    unit_price = price_override if price_override is not None else row["unit_price_ordered"]
    subtotal = qty * unit_price
    gst = money(subtotal * 0.15)
    total = money(subtotal + gst)

    invoice_id = next_invoice_id()
    fake_po_id = f"PO-2026-{999000 + RNG.randint(1, 900):06d}"
    inv = SupplierInvoiceRow(
        invoice_id=invoice_id, invoice_line_id=f"{invoice_id}-L01",
        invoice_date=invoice_date.isoformat(), supplier_id=row["supplier_id"],
        po_id=(fake_po_id if bad_po else row["po_id"]),
        po_line_id=(f"{fake_po_id}-L01" if bad_po else line_id),
        sku=row["sku"], qty_invoiced=qty, unit_price_invoiced=money(unit_price),
        gst_amount=gst, total_incl_gst=total, due_date=(invoice_date + timedelta(days=30)).isoformat(),
    )
    invoice_rows.append(inv)
    return inv, total


def make_gl_entry(invoice: SupplierInvoiceRow, store_id: str, *, cutoff_direction: int = 0) -> GlExtractRow:
    invoice_date = date.fromisoformat(invoice.invoice_date)
    if cutoff_direction:
        posting_date = cutoff_posting_date(invoice_date, cutoff_direction)
    else:
        raw = invoice_date + timedelta(days=RNG.randint(1, 5))
        posting_date = clamp_to_same_month(invoice_date, raw)
    period = period_of(posting_date)
    gl = GlExtractRow(
        gl_entry_id=next_gl_id(), posting_date=posting_date.isoformat(), period=period,
        account_code="2100", account_name="Accounts Payable - Trade", cost_centre=store_id,
        debit_amount=invoice.total_incl_gst, credit_amount=0.00,
        source_doc_type="AP_INVOICE", source_doc_id=invoice.invoice_id,
    )
    gl_rows.append(gl)
    return gl


def add_ground_truth(record_id: str, fault_type: str, subtype: str, supplier_id: str,
                      amount: float, detail: str, anchor_date: date, cls: str = "seeded"):
    ground_truth.append(GroundTruthRow(
        record_id=record_id, fault_type=fault_type, subtype=subtype, cls=cls,
        supplier_id=supplier_id, amount=money(amount), detail=detail,
    ))
    if cls != "seeded":
        # boundary_control / blind_spot: no automated exception was ever
        # raised for these (a correct rule stays silent on a control; a
        # blind spot is invisible to the rule by design), so there's
        # nothing for exception_resolutions to track.
        return
    cleared_date = None
    if RNG.random() >= 0.35:
        candidate = anchor_date + timedelta(days=RNG.randint(5, 55))
        if candidate < REPORT_DATE:
            cleared_date = candidate
    exception_resolutions.append(ExceptionResolutionRow(
        exception_key=record_id, owner=RNG.choice(OWNERS),
        cleared_date=cleared_date.isoformat() if cleared_date else "",
    ))


# -- normal, invoiced-cleanly lines (no fault) --
for line_id in normal_invoiced_lines:
    row = po_lookup[line_id]
    inv, _ = make_invoice(line_id)
    make_gl_entry(inv, row["store_id"])

# -- cut-off timing faults (16) --
for line_id in cutoff_lines:
    row = po_lookup[line_id]
    inv, _ = make_invoice(line_id)
    direction = RNG.choice([1, -1])
    gl = make_gl_entry(inv, row["store_id"], cutoff_direction=direction)
    add_ground_truth(
        inv.invoice_line_id, "cutoff_timing", f"gl_period_{'plus1' if direction == 1 else 'minus1'}",
        row["supplier_id"], inv.total_incl_gst,
        f"invoice period {period_of(date.fromisoformat(inv.invoice_date))} vs gl period {gl.period}",
        date.fromisoformat(inv.invoice_date),
    )

# -- tolerance / price variance faults (14) --
for line_id in tolerance_lines:
    row = po_lookup[line_id]
    ordered_price = row["unit_price_ordered"]
    qty = row["qty_ordered"]
    min_pct_for_20 = 20.01 / (qty * ordered_price)
    pct = max(RNG.uniform(0.03, 0.10), min_pct_for_20 + 0.005)
    sign = RNG.choice([1, -1])
    invoiced_price = round(ordered_price * (1 + sign * pct), 2)
    inv, _ = make_invoice(line_id, price_override=invoiced_price)
    make_gl_entry(inv, row["store_id"])
    dollar_variance = abs(invoiced_price - ordered_price) * qty
    add_ground_truth(
        inv.invoice_line_id, "tolerance_price_variance", "unit_price_breach",
        row["supplier_id"], dollar_variance,
        f"ordered {ordered_price:.2f} vs invoiced {invoiced_price:.2f}, qty {qty}",
        date.fromisoformat(inv.invoice_date),
    )

# -- orphaned reference: bad po_id (3) --
seeded_orphan_badpo_invoice_ids: set[str] = set()
for line_id in orphan_badpo_lines:
    row = po_lookup[line_id]
    inv, _ = make_invoice(line_id, bad_po=True)
    make_gl_entry(inv, row["store_id"])
    seeded_orphan_badpo_invoice_ids.add(inv.invoice_line_id)
    add_ground_truth(
        inv.invoice_line_id, "orphaned_reference", "invoice_bad_po_id",
        row["supplier_id"], inv.total_incl_gst,
        f"invoice po_id {inv.po_id} does not resolve to any purchase_orders row",
        date.fromisoformat(inv.invoice_date),
    )

# -- orphaned reference: invoiced with no GRN (3) --
for line_id in orphan_nogrn_lines:
    row = po_lookup[line_id]
    inv, _ = make_invoice(line_id)
    make_gl_entry(inv, row["store_id"])
    add_ground_truth(
        inv.invoice_line_id, "orphaned_reference", "invoice_before_grn",
        row["supplier_id"], inv.total_incl_gst,
        f"po_line {line_id} invoiced with no goods_receipts row as of invoice date",
        date.fromisoformat(inv.invoice_date),
    )

# -- duplicate invoice (12 pairs = 24 rows) --
for line_id in duplicate_original_lines:
    row = po_lookup[line_id]
    original, _ = make_invoice(line_id)
    make_gl_entry(original, row["store_id"])

    copy_date = date.fromisoformat(original.invoice_date) + timedelta(days=RNG.randint(1, 14))
    copy, _ = make_invoice(line_id, price_override=row["unit_price_ordered"], invoice_date=copy_date)
    make_gl_entry(copy, row["store_id"])
    add_ground_truth(
        copy.invoice_line_id, "duplicate_invoice", "near_duplicate_pair",
        row["supplier_id"], copy.total_incl_gst,
        f"duplicate of {original.invoice_id} (pair: {original.invoice_id} / {copy.invoice_id})",
        date.fromisoformat(copy.invoice_date),
    )

# -- orphaned reference: GL entry with no matching invoice (2) --
N_GL_ORPHANS = 2
seeded_gl_orphan_ids: set[str] = set()
for i in range(N_GL_ORPHANS):
    fake_invoice_id = f"INV-2026-{999900 + i:06d}"
    seeded_gl_orphan_ids.add(fake_invoice_id)
    d = QUARTER_START + timedelta(days=RNG.randint(10, 75))
    store_id = RNG.choice(STORES)
    amount = money(RNG.uniform(80, 4500))
    gl = GlExtractRow(
        gl_entry_id=next_gl_id(), posting_date=d.isoformat(), period=period_of(d),
        account_code="2100", account_name="Accounts Payable - Trade", cost_centre=store_id,
        debit_amount=amount, credit_amount=0.00,
        source_doc_type="AP_INVOICE", source_doc_id=fake_invoice_id,
    )
    gl_rows.append(gl)
    add_ground_truth(
        gl.gl_entry_id, "orphaned_reference", "gl_no_matching_invoice",
        "UNKNOWN", amount, f"gl_extract source_doc_id {fake_invoice_id} does not resolve to any invoice_id",
        d,
    )

# ---------------------------------------------------------------------------
# 4a. Boundary controls (SPEC §2.4, gate v0.4): seeded just OUTSIDE each
# rule's threshold, so a correctly-implemented rule stays silent on them.
# class="boundary_control" -- excluded from the 50-fault count (§2.1) and
# from exception_resolutions (nothing was ever raised to clear).
# ---------------------------------------------------------------------------

# -- Rule B (2): pct just under 2%, and dollar just under $20 --
for i, line_id in enumerate(b_boundary_lines):
    row = po_lookup[line_id]
    ordered_price = row["unit_price_ordered"]
    qty = row["qty_ordered"]
    sign = RNG.choice([1, -1])
    if i == 0:
        pct = 0.018  # under the 2% threshold; line_value cap keeps dollar under $20 too
        invoiced_price = round(ordered_price * (1 + sign * pct), 2)
        subtype = "boundary_pct_under_threshold"
    else:
        target_dollar = 18.00  # under the $20 threshold; line_value cap pushes pct over 2%
        invoiced_price = round(ordered_price + sign * (target_dollar / qty), 2)
        subtype = "boundary_dollar_under_threshold"
    inv, _ = make_invoice(line_id, price_override=invoiced_price)
    make_gl_entry(inv, row["store_id"])
    actual_pct = abs(inv.unit_price_invoiced - ordered_price) / ordered_price
    actual_dollar = abs(inv.unit_price_invoiced - ordered_price) * qty
    add_ground_truth(
        inv.invoice_line_id, "tolerance_price_variance", subtype,
        row["supplier_id"], actual_dollar,
        f"boundary control: pct={actual_pct:.4f} dollar={actual_dollar:.2f} -- "
        f"must NOT trip Rule B (needs both >2% and >$20)",
        date.fromisoformat(inv.invoice_date), cls="boundary_control",
    )

# -- Rule C (2): 17 days apart (amount matches), and $1.50 apart (within days) --
for i, line_id in enumerate(c_boundary_lines):
    row = po_lookup[line_id]
    original, _ = make_invoice(line_id)
    make_gl_entry(original, row["store_id"])
    orig_date = date.fromisoformat(original.invoice_date)
    if i == 0:
        copy_date = orig_date + timedelta(days=17)  # outside the 15-day window
        copy_price = row["unit_price_ordered"]
        subtype = "boundary_days_over_threshold"
    else:
        copy_date = orig_date + timedelta(days=RNG.randint(1, 10))  # inside the window
        subtotal_delta = 1.50 / 1.15  # so the final total_incl_gst differs by ~$1.50
        copy_price = round(row["unit_price_ordered"] + subtotal_delta / row["qty_ordered"], 2)
        subtype = "boundary_dollar_over_threshold"
    copy, _ = make_invoice(line_id, price_override=copy_price, invoice_date=copy_date)
    make_gl_entry(copy, row["store_id"])
    date_gap = (date.fromisoformat(copy.invoice_date) - orig_date).days
    dollar_gap = abs(copy.total_incl_gst - original.total_incl_gst)
    add_ground_truth(
        copy.invoice_line_id, "duplicate_invoice", subtype,
        row["supplier_id"], copy.total_incl_gst,
        f"boundary control vs {original.invoice_id}: {date_gap}d apart, ${dollar_gap:.2f} total diff -- "
        f"must NOT trip Rule C (needs both <=15d and <=$1)",
        date.fromisoformat(copy.invoice_date), cls="boundary_control",
    )

# -- Rule D (2): invoice on the last day of its period, correctly posted
# in that same period -- the classic cutoff-risk moment, handled right --
for line_id in d_boundary_lines:
    row = po_lookup[line_id]
    boundary_date = last_day_of_month(grn_date_by_line[line_id])
    inv, _ = make_invoice(line_id, invoice_date=boundary_date)
    gl = make_gl_entry(inv, row["store_id"])
    add_ground_truth(
        inv.invoice_line_id, "cutoff_timing", "boundary_period_end_correctly_posted",
        row["supplier_id"], inv.total_incl_gst,
        f"boundary control: invoice on last day of {gl.period}, GL posted {gl.period} too -- "
        f"must NOT trip Rule D",
        date.fromisoformat(inv.invoice_date), cls="boundary_control",
    )

# -- Rule A (2): GRN and invoice dated the same day --
for line_id in a_boundary_lines:
    row = po_lookup[line_id]
    grn_date = grn_date_by_line[line_id]
    inv, _ = make_invoice(line_id, invoice_date=grn_date)
    make_gl_entry(inv, row["store_id"])
    add_ground_truth(
        inv.invoice_line_id, "orphaned_reference", "boundary_same_day_grn_and_invoice",
        row["supplier_id"], inv.total_incl_gst,
        f"boundary control: GRN and invoice both dated {grn_date.isoformat()} -- "
        f"must NOT trip Rule A ('as of' the invoice date includes same-day)",
        date.fromisoformat(inv.invoice_date), cls="boundary_control",
    )

# ---------------------------------------------------------------------------
# 4b. Blind spots (SPEC §2.4, gate v0.4): genuine anomalies the rules miss
# BY DESIGN, not by bug. class="blind_spot" -- excluded from §4.2 recall
# counts and from exception_resolutions (no automated exception was ever
# raised for these).
# ---------------------------------------------------------------------------

# -- Rule C blind spot: duplicate invoice 20 days apart, outside the window --
row = po_lookup[blind_dup_line]
original, _ = make_invoice(blind_dup_line)
make_gl_entry(original, row["store_id"])
copy_date = date.fromisoformat(original.invoice_date) + timedelta(days=20)
copy, _ = make_invoice(blind_dup_line, price_override=row["unit_price_ordered"], invoice_date=copy_date)
make_gl_entry(copy, row["store_id"])
add_ground_truth(
    copy.invoice_line_id, "duplicate_invoice", "blind_spot_days_over_window",
    row["supplier_id"], copy.total_incl_gst,
    f"blind spot: near-duplicate of {original.invoice_id}, 20 days apart -- genuinely a "
    f"duplicate, but outside Rule C's 15-day window by design",
    date.fromisoformat(copy.invoice_date), cls="blind_spot",
)

# -- Rule B blind spot: large pct variance on a low-value line stays under
# the $20 floor -- the exact trade-off SPEC §3.3 documents --
row = po_lookup[blind_tolerance_line]
ordered_price = row["unit_price_ordered"]
qty = row["qty_ordered"]
sign = RNG.choice([1, -1])
pct = 0.15
invoiced_price = round(ordered_price * (1 + sign * pct), 2)
inv, _ = make_invoice(blind_tolerance_line, price_override=invoiced_price)
make_gl_entry(inv, row["store_id"])
actual_dollar = abs(inv.unit_price_invoiced - ordered_price) * qty
add_ground_truth(
    inv.invoice_line_id, "tolerance_price_variance", "blind_spot_low_value_dollar_floor",
    row["supplier_id"], actual_dollar,
    f"blind spot: {pct:.0%} price variance on a low-value line (${actual_dollar:.2f} variance) -- "
    f"genuinely a breach, but under Rule B's $20 floor by design (SPEC.md §3.3 trade-off)",
    date.fromisoformat(inv.invoice_date), cls="blind_spot",
)

# -- Rule A blind spot: invoice mis-keyed to a real but WRONG po_line_id --
row = po_lookup[blind_wrongpo_target_line]
legit_inv, _ = make_invoice(blind_wrongpo_target_line)  # the line's own legitimate invoice
make_gl_entry(legit_inv, row["store_id"])
wrong_supplier = RNG.choice([s for s in SUPPLIERS if s != row["supplier_id"]])
wrong_inv, _ = make_invoice(blind_wrongpo_target_line)
wrong_inv.supplier_id = wrong_supplier
make_gl_entry(wrong_inv, row["store_id"])
add_ground_truth(
    wrong_inv.invoice_line_id, "orphaned_reference", "blind_spot_valid_but_wrong_po",
    wrong_supplier, wrong_inv.total_incl_gst,
    f"blind spot: {wrong_supplier} invoiced against {row['po_id']}/{blind_wrongpo_target_line}, "
    f"which belongs to {row['supplier_id']} -- po_id resolves cleanly, so Rule A's "
    f"existence-only check can't catch a valid-but-wrong reference",
    date.fromisoformat(wrong_inv.invoice_date), cls="blind_spot",
)

# -- background GL noise: PAYMENT / ACCRUAL / MANUAL_JE (unseeded, no faults) --
PAYMENT_RATE = 0.75
for inv in list(invoice_rows):
    if RNG.random() > PAYMENT_RATE:
        continue
    due = date.fromisoformat(inv.due_date)
    pay_date = due + timedelta(days=RNG.randint(-5, 10))
    row = po_lookup.get(inv.po_line_id)
    store_id = row["store_id"] if row else RNG.choice(STORES)
    gl_rows.append(GlExtractRow(
        gl_entry_id=next_gl_id(), posting_date=pay_date.isoformat(), period=period_of(pay_date),
        account_code="1000", account_name="Bank Account - Operating", cost_centre=store_id,
        debit_amount=0.00, credit_amount=inv.total_incl_gst,
        source_doc_type="PAYMENT", source_doc_id=inv.invoice_id,
    ))

for month in (4, 5, 6):
    month_end = date(2026, month, calendar.monthrange(2026, month)[1])
    for _ in range(8):
        d = month_end - timedelta(days=RNG.randint(0, 2))
        gl_rows.append(GlExtractRow(
            gl_entry_id=next_gl_id(), posting_date=d.isoformat(), period=period_of(d),
            account_code="6100", account_name="Accrued Expenses", cost_centre=RNG.choice(STORES),
            debit_amount=money(RNG.uniform(200, 3000)), credit_amount=0.00,
            source_doc_type="ACCRUAL", source_doc_id="",
        ))
    for _ in range(6):
        d = month_end - timedelta(days=RNG.randint(0, 2))
        gl_rows.append(GlExtractRow(
            gl_entry_id=next_gl_id(), posting_date=d.isoformat(), period=period_of(d),
            account_code="9999", account_name="Manual Adjustment", cost_centre=RNG.choice(STORES),
            debit_amount=money(RNG.uniform(50, 1500)), credit_amount=0.00,
            source_doc_type="MANUAL_JE", source_doc_id="",
        ))

# ---------------------------------------------------------------------------
# 5. POS sales (independent, no faults -- SPEC §1.5 role note)
# ---------------------------------------------------------------------------

pos_rows: list[PosSaleRow] = []
N_POS_SALES = 4500
txn_seq = 0
for _ in range(N_POS_SALES):
    txn_seq += 1
    sku = RNG.choice(SKUS)
    store_id = RNG.choice(STORES)
    d = QUARTER_START + timedelta(days=RNG.randint(0, (QUARTER_END - QUARTER_START).days))
    t = datetime.combine(d, datetime.min.time()) + timedelta(
        hours=RNG.randint(7, 20), minutes=RNG.randint(0, 59), seconds=RNG.randint(0, 59))
    qty = RNG.randint(1, 6)
    unit_price = round(sku.base_price * RNG.uniform(1.3, 1.9), 2)
    total = money(unit_price * qty)
    pos_rows.append(PosSaleRow(
        transaction_id=f"TXN-2026-{txn_seq:07d}", transaction_datetime=t.strftime("%Y-%m-%d %H:%M:%S"),
        store_id=store_id, sku=sku.sku, qty_sold=qty, unit_price_sold=unit_price,
        total_incl_gst=total, payment_method=RNG.choice(PAYMENT_METHODS),
    ))

# ---------------------------------------------------------------------------
# 6. Anti-collision validation (SPEC §6)
# ---------------------------------------------------------------------------


def check_rule_b_collisions() -> int:
    """Non-seeded invoice lines must not accidentally trip Rule B (>2% AND >$20)."""
    seeded_ids = {inv.invoice_line_id for inv in invoice_rows if inv.po_line_id in tolerance_set}
    collisions = 0
    for inv in invoice_rows:
        if inv.invoice_line_id in seeded_ids:
            continue
        po = po_lookup.get(inv.po_line_id)
        if po is None:
            continue  # unresolved po_id (orphan) -- Rule A territory, not Rule B
        ordered = po["unit_price_ordered"]
        pct = abs(inv.unit_price_invoiced - ordered) / ordered
        dollar = abs(inv.unit_price_invoiced - ordered) * inv.qty_invoiced
        if pct > 0.02 and dollar > 20:
            collisions += 1
    return collisions


def known_duplicate_pair_ids() -> set[frozenset]:
    """The 12 officially-designated seeded pairs only -- boundary-control
    and blind-spot duplicate rows (class != seeded) use a different detail
    format and are deliberately NOT excluded here: if one of them ever did
    satisfy Rule C's condition, that's a real construction bug we want
    find_rule_c_collisions to surface, not silently wave through."""
    pair_ids: set[frozenset] = set()
    for gt in ground_truth:
        if gt.fault_type != "duplicate_invoice" or gt.cls != "seeded":
            continue
        # detail format: "duplicate of {orig} (pair: {orig} / {copy})"
        orig_id = gt.detail.split("duplicate of ")[1].split(" ")[0]
        copy_id = gt.record_id.rsplit("-L", 1)[0]
        pair_ids.add(frozenset({orig_id, copy_id}))
    return pair_ids


def check_rule_a_collisions() -> int:
    """Every invoice/GL row not deliberately seeded as a Rule A orphan
    (SPEC §3.2) must: resolve po_id/po_line_id to a real PO, have a GRN
    dated on or before the invoice date, and (for AP_INVOICE gl_extract
    rows) resolve source_doc_id to a real invoice_id."""
    grn_dates_by_line: dict[str, list[date]] = {}
    for g in grn_rows:
        grn_dates_by_line.setdefault(g.po_line_id, []).append(date.fromisoformat(g.grn_date))

    violations = 0
    for inv in invoice_rows:
        if inv.invoice_line_id in seeded_orphan_badpo_invoice_ids:
            continue
        po = po_lookup.get(inv.po_line_id)
        if po is None:
            violations += 1
            continue
        if inv.po_line_id in orphan_nogrn_set:
            continue  # deliberately seeded: invoiced before/without a GRN
        invoice_date = date.fromisoformat(inv.invoice_date)
        dates = grn_dates_by_line.get(inv.po_line_id, [])
        if not any(d <= invoice_date for d in dates):
            violations += 1

    real_invoice_ids = {inv.invoice_id for inv in invoice_rows}
    for gl in gl_rows:
        if gl.source_doc_type != "AP_INVOICE" or not gl.source_doc_id:
            continue
        if gl.source_doc_id in seeded_gl_orphan_ids:
            continue
        if gl.source_doc_id not in real_invoice_ids:
            violations += 1
    return violations


def check_rule_d_collisions() -> int:
    """Every AP_INVOICE gl_extract row not deliberately seeded as a Rule D
    cut-off fault must share its invoice's accounting period."""
    gl_by_invoice_id: dict[str, list[GlExtractRow]] = {}
    for gl in gl_rows:
        if gl.source_doc_type == "AP_INVOICE" and gl.source_doc_id:
            gl_by_invoice_id.setdefault(gl.source_doc_id, []).append(gl)

    violations = 0
    for inv in invoice_rows:
        if inv.po_line_id in cutoff_set:
            continue
        invoice_period = period_of(date.fromisoformat(inv.invoice_date))
        for gl in gl_by_invoice_id.get(inv.invoice_id, []):
            if gl.period != invoice_period:
                violations += 1
    return violations


def check_qty_equality() -> int:
    """Every invoice line's qty_invoiced must equal its PO's qty_ordered
    and, where a GRN exists, the GRN's qty_received -- the quantity-
    mismatch check (SPEC §3.1) is unseeded, so this must hold with zero
    exceptions across every row, not just the fault-injected ones."""
    grn_qty_by_line: dict[str, int] = {}
    for g in grn_rows:
        grn_qty_by_line[g.po_line_id] = grn_qty_by_line.get(g.po_line_id, 0) + g.qty_received

    violations = 0
    for inv in invoice_rows:
        po = po_lookup.get(inv.po_line_id)
        if po is None:
            continue
        if inv.qty_invoiced != po["qty_ordered"]:
            violations += 1
            continue
        grn_qty = grn_qty_by_line.get(inv.po_line_id)
        if grn_qty is not None and inv.qty_invoiced != grn_qty:
            violations += 1
    return violations


def find_rule_c_collisions() -> list[tuple[SupplierInvoiceRow, SupplierInvoiceRow]]:
    """Non-seeded invoice pairs must not accidentally trip Rule C (same supplier,
    total within $1, dates within 15 days) outside the 12 designated pairs."""
    pair_ids = known_duplicate_pair_ids()
    by_supplier: dict[str, list[SupplierInvoiceRow]] = {}
    for inv in invoice_rows:
        by_supplier.setdefault(inv.supplier_id, []).append(inv)

    found = []
    for supplier_id, invs in by_supplier.items():
        invs_sorted = sorted(invs, key=lambda r: r.invoice_date)
        for i in range(len(invs_sorted)):
            for j in range(i + 1, len(invs_sorted)):
                a, b = invs_sorted[i], invs_sorted[j]
                d1 = date.fromisoformat(a.invoice_date)
                d2 = date.fromisoformat(b.invoice_date)
                if (d2 - d1).days > 15:
                    break
                if abs(a.total_incl_gst - b.total_incl_gst) <= 1.0 and a.invoice_id != b.invoice_id:
                    if frozenset({a.invoice_id, b.invoice_id}) in pair_ids:
                        continue
                    found.append((a, b))
    return found


def repricing_invoice(inv: SupplierInvoiceRow, bump: float) -> None:
    """Nudge an invoice's amount to break an accidental Rule C collision.
    Bump is well under the $20 Rule B threshold, so this can't create a new
    tolerance-breach collision. Mirrors the change into gl_extract (AP_INVOICE
    debit and any linked PAYMENT credit) and, if the row is itself a seeded
    fault, into its ground-truth amount -- these must never drift apart."""
    new_subtotal = inv.qty_invoiced * inv.unit_price_invoiced + bump
    inv.unit_price_invoiced = money(new_subtotal / inv.qty_invoiced)
    subtotal = inv.qty_invoiced * inv.unit_price_invoiced
    inv.gst_amount = money(subtotal * 0.15)
    inv.total_incl_gst = money(subtotal + inv.gst_amount)
    for gl in gl_rows:
        if gl.source_doc_id != inv.invoice_id:
            continue
        if gl.source_doc_type == "AP_INVOICE":
            gl.debit_amount = inv.total_incl_gst
        elif gl.source_doc_type == "PAYMENT":
            gl.credit_amount = inv.total_incl_gst
    for gt in ground_truth:
        if gt.record_id == inv.invoice_line_id:
            gt.amount = inv.total_incl_gst


rule_b_collisions = check_rule_b_collisions()

gt_record_ids = {gt.record_id for gt in ground_truth}
rule_c_collisions_before = len(find_rule_c_collisions())
for _ in range(5):
    collisions = find_rule_c_collisions()
    if not collisions:
        break
    for a, b in collisions:
        # prefer perturbing whichever side isn't a seeded fault record,
        # so remediation never silently rewrites a ground-truth amount
        target = b if b.invoice_line_id not in gt_record_ids else a
        repricing_invoice(target, bump=round(3.00 + RNG.uniform(0, 3), 2))
rule_c_collisions = len(find_rule_c_collisions())
rule_b_collisions_after_remediation = check_rule_b_collisions()
rule_a_collisions = check_rule_a_collisions()
rule_d_collisions = check_rule_d_collisions()
qty_equality_violations = check_qty_equality()

# ---------------------------------------------------------------------------
# 7. Write CSVs
# ---------------------------------------------------------------------------


def write_csv(path: Path, rows: list, rename: dict[str, str] | None = None) -> int:
    if not rows:
        path.write_text("")
        return 0
    rename = rename or {}
    fieldnames = [rename.get(f.name, f.name) for f in fields(rows[0])]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            d = asdict(row)
            out = {}
            for k, v in d.items():
                key = rename.get(k, k)
                if isinstance(v, float):
                    out[key] = f"{v:.2f}"
                elif v is None:
                    out[key] = ""
                else:
                    out[key] = v
            writer.writerow(out)
    return len(rows)


DATA_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

counts = {
    "purchase_orders.csv": write_csv(DATA_DIR / "purchase_orders.csv", po_rows),
    "goods_receipts.csv": write_csv(DATA_DIR / "goods_receipts.csv", grn_rows),
    "supplier_invoices.csv": write_csv(DATA_DIR / "supplier_invoices.csv", invoice_rows),
    "gl_extract.csv": write_csv(DATA_DIR / "gl_extract.csv", gl_rows),
    "pos_sales.csv": write_csv(DATA_DIR / "pos_sales.csv", pos_rows),
    "exception_resolutions.csv": write_csv(DATA_DIR / "exception_resolutions.csv", exception_resolutions),
    "ground_truth_faults.csv": write_csv(DATA_DIR / "ground_truth_faults.csv", ground_truth, rename={"cls": "class"}),
}

# ---------------------------------------------------------------------------
# 8. Summary report
# ---------------------------------------------------------------------------

fault_counts: dict[str, int] = {}
class_counts: dict[str, int] = {}
for gt in ground_truth:
    class_counts[gt.cls] = class_counts.get(gt.cls, 0) + 1
    if gt.cls == "seeded":
        fault_counts[gt.fault_type] = fault_counts.get(gt.fault_type, 0) + 1

spec_targets = {
    "cutoff_timing": 16,
    "tolerance_price_variance": 14,
    "duplicate_invoice": 12,
    "orphaned_reference": 8,
}

lines = []
lines.append("=== Row counts ===")
for name, n in counts.items():
    lines.append(f"  {name:<28} {n:>6}")

lines.append("")
lines.append("=== Fault counts by type vs SPEC.md §2.1 ===")
total_actual = 0
total_target = 0
all_match = True
for fault_type, target in spec_targets.items():
    actual = fault_counts.get(fault_type, 0)
    total_actual += actual
    total_target += target
    status = "OK" if actual == target else "MISMATCH"
    if actual != target:
        all_match = False
    lines.append(f"  {fault_type:<28} actual={actual:<4} spec={target:<4} [{status}]")
lines.append(f"  {'TOTAL':<28} actual={total_actual:<4} spec={total_target:<4} "
              f"[{'OK' if total_actual == total_target == 50 else 'MISMATCH'}]")

lines.append("")
lines.append("=== Ground truth classes (SPEC.md §2.4) ===")
for cls_name in ("seeded", "boundary_control", "blind_spot"):
    lines.append(f"  {cls_name:<20} {class_counts.get(cls_name, 0)}")
lines.append(f"  {'TOTAL':<20} {len(ground_truth)}")

lines.append("")
lines.append("=== Anti-collision checks (SPEC.md §6) ===")
lines.append(f"  Rule A (orphaned)  accidental collisions among non-seeded rows:  {rule_a_collisions}")
lines.append(f"  Rule B (tolerance) accidental collisions among non-seeded lines: {rule_b_collisions}")
lines.append(f"  Rule C (duplicate) accidental collisions before remediation:     {rule_c_collisions_before}")
lines.append(f"  Rule C (duplicate) accidental collisions after remediation:      {rule_c_collisions}")
lines.append(f"  Rule B collisions after Rule-C remediation (must stay 0):        {rule_b_collisions_after_remediation}")
lines.append(f"  Rule D (cut-off)   accidental collisions among non-seeded rows:  {rule_d_collisions}")
lines.append(f"  Quantity-equality violations (qty_invoiced == ordered == received): {qty_equality_violations}")
lines.append("  (boundary_control rows above are scanned by these same checks -- a")
lines.append("   nonzero count would mean one of them accidentally trips its own rule)")

lines.append("")
lines.append("=== Exception resolutions ===")
n_open = sum(1 for r in exception_resolutions if r.cleared_date == "")
n_cleared = len(exception_resolutions) - n_open
lines.append(f"  open (cleared_date NULL): {n_open}   cleared: {n_cleared}   total: {len(exception_resolutions)}")

report = "\n".join(lines)
print(report)

(OUTPUT_DIR / "generation_summary.txt").write_text(report + "\n")

if (not all_match or rule_a_collisions or rule_b_collisions or rule_c_collisions
        or rule_b_collisions_after_remediation or rule_d_collisions or qty_equality_violations):
    raise SystemExit("Generation did not meet spec -- see mismatches above.")
