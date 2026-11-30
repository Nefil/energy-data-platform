{% macro clock_key(ts) -%}
  (extract(hour from ({{ ts }} at time zone 'Europe/Warsaw'))::int * 4
   + extract(minute from ({{ ts }} at time zone 'Europe/Warsaw'))::int / 15)
{%- endmacro %}