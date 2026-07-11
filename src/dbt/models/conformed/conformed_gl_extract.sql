select
    *,
    period as gl_period
from {{ ref('stg_gl_extract') }}
