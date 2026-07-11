select
    po_id,
    po_line_id,
    cast(po_date as date)                     as po_date,
    supplier_id,
    store_id,
    sku,
    product_desc,
    cast(qty_ordered as integer)              as qty_ordered,
    cast(unit_price_ordered as decimal(10,2)) as unit_price_ordered,
    po_status,
    buyer_id,
    cast(expected_delivery_date as date)      as expected_delivery_date
from {{ source('raw', 'purchase_orders') }}
