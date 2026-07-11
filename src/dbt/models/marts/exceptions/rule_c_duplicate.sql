-- Rule C -- Duplicate Invoice (SPEC.md §3.4): same supplier_id,
-- total_incl_gst within $1, invoice_date within a 15-day window, different
-- invoice_id. Keep-first convention: the later row (by invoice_date, ties
-- broken by invoice_id) is the designated exception; the earlier twin is
-- left unflagged. Implemented as an EXISTS semi-join (not a self-join
-- union) so a row with more than one earlier near-match still produces
-- exactly one flagged row, not a duplicate row per match.

with invoices as (
    select * from {{ ref('conformed_supplier_invoices') }}
)

select
    b.invoice_line_id as record_id,
    'C'                as rule,
    'duplicate_invoice' as fault_type,
    'near_duplicate_pair' as subtype,
    b.supplier_id,
    b.invoice_date     as detected_date,
    b.total_incl_gst   as dollar_at_risk
from invoices b
where exists (
    select 1
    from invoices a
    where a.supplier_id = b.supplier_id
      and a.invoice_id <> b.invoice_id
      and abs(a.total_incl_gst - b.total_incl_gst) <= 1.00
      and abs(date_diff('day', a.invoice_date, b.invoice_date)) <= 15
      and (
            a.invoice_date < b.invoice_date
            or (a.invoice_date = b.invoice_date and a.invoice_id < b.invoice_id)
          )
)
