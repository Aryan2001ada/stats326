-- Rule sanity: every row rule_c_duplicate flags must have a real earlier
-- twin satisfying SPEC.md §3.4 (same supplier, total within $1, invoice
-- date within 15 days, different invoice_id) -- re-derived independently
-- of the model's own EXISTS clause. Does not touch ground_truth_faults.csv.

select r.*
from {{ ref('rule_c_duplicate') }} r
inner join {{ ref('conformed_supplier_invoices') }} b
    on b.invoice_line_id = r.record_id
where not exists (
    select 1
    from {{ ref('conformed_supplier_invoices') }} a
    where a.supplier_id = b.supplier_id
      and a.invoice_id <> b.invoice_id
      and abs(a.total_incl_gst - b.total_incl_gst) <= 1.00
      and abs(date_diff('day', a.invoice_date, b.invoice_date)) <= 15
      and (
            a.invoice_date < b.invoice_date
            or (a.invoice_date = b.invoice_date and a.invoice_id < b.invoice_id)
          )
)
