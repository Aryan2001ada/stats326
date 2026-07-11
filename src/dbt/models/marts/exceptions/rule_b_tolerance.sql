-- Rule B -- Price Tolerance Breach (SPEC.md §3.3): flags when BOTH
-- |unit_price_invoiced - unit_price_ordered| / unit_price_ordered > 2%
-- AND the resulting line-level dollar variance exceeds $20 NZD.

with matched as (
    select
        i.invoice_line_id,
        i.supplier_id,
        i.invoice_date,
        i.qty_invoiced,
        i.unit_price_invoiced,
        p.unit_price_ordered,
        abs(i.unit_price_invoiced - p.unit_price_ordered) / p.unit_price_ordered as pct_variance,
        abs(i.unit_price_invoiced - p.unit_price_ordered) * i.qty_invoiced       as dollar_variance
    from {{ ref('conformed_supplier_invoices') }} i
    inner join {{ ref('conformed_purchase_orders') }} p
        on i.po_id = p.po_id and i.po_line_id = p.po_line_id
)

select
    invoice_line_id           as record_id,
    'B'                       as rule,
    'tolerance_price_variance' as fault_type,
    'unit_price_breach'       as subtype,
    supplier_id,
    invoice_date              as detected_date,
    dollar_variance           as dollar_at_risk,
    pct_variance,
    dollar_variance
from matched
where pct_variance > 0.02
  and dollar_variance > 20
