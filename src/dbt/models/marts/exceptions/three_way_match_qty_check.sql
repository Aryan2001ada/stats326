-- Defensive three-way-match check (SPEC.md §3.1, §6): quantity mismatch
-- between what was ordered, received, and invoiced. Not seeded, not
-- scored -- explicitly excluded from precision/recall (SPEC.md §4.4) --
-- and deliberately NOT unioned into fct_exceptions so it can never
-- accidentally enter the scored population.

with invoices as (
    select * from {{ ref('conformed_supplier_invoices') }}
),

purchase_order_lines as (
    select * from {{ ref('conformed_purchase_orders') }}
),

goods_receipt_totals as (
    select po_line_id, sum(qty_received) as qty_received
    from {{ ref('conformed_goods_receipts') }}
    group by po_line_id
)

select
    i.invoice_line_id,
    i.po_line_id,
    i.qty_invoiced,
    p.qty_ordered,
    g.qty_received
from invoices i
inner join purchase_order_lines p
    on i.po_id = p.po_id and i.po_line_id = p.po_line_id
left join goods_receipt_totals g
    on g.po_line_id = i.po_line_id
where i.qty_invoiced <> p.qty_ordered
   or (g.qty_received is not null and i.qty_invoiced <> g.qty_received)
