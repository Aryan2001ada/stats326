select
    *,
    cleared_date is null as is_open
from {{ ref('stg_exception_resolutions') }}
