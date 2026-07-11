select
    transaction_id,
    cast(transaction_datetime as timestamp)   as transaction_datetime,
    store_id,
    sku,
    cast(qty_sold as integer)                 as qty_sold,
    cast(unit_price_sold as decimal(10,2))    as unit_price_sold,
    cast(total_incl_gst as decimal(10,2))     as total_incl_gst,
    payment_method
from {{ source('raw', 'pos_sales') }}
