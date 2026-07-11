select
    invoice_id,
    invoice_line_id,
    cast(invoice_date as date)                  as invoice_date,
    supplier_id,
    po_id,
    po_line_id,
    sku,
    cast(qty_invoiced as integer)               as qty_invoiced,
    cast(unit_price_invoiced as decimal(10,2))  as unit_price_invoiced,
    cast(gst_amount as decimal(10,2))           as gst_amount,
    cast(total_incl_gst as decimal(10,2))       as total_incl_gst,
    cast(due_date as date)                      as due_date
from {{ source('raw', 'supplier_invoices') }}
