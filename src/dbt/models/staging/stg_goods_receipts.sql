select
    grn_id,
    po_id,
    po_line_id,
    cast(grn_date as date)        as grn_date,
    sku,
    cast(qty_received as integer) as qty_received,
    store_id,
    received_by
from {{ source('raw', 'goods_receipts') }}
