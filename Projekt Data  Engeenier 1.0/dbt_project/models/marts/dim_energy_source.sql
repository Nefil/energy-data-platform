select distinct technology, category='renewable' as is_renewable
from {{ ref('technology_names') }} where category <> 'auxiliary'