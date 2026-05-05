# dbt (data build tool) Best Practices

## What is dbt?

dbt is a transformation tool that enables data analysts and engineers to transform data in their warehouse using SQL. It brings software engineering practices (testing, documentation, version control) to data transformation.

**dbt does the T in ELT** — it doesn't extract or load data; it transforms data already in your warehouse.

## Project Structure

```
my_dbt_project/
├── dbt_project.yml          # Project configuration
├── profiles.yml             # Connection profiles (not in git)
├── packages.yml             # dbt packages
├── models/
│   ├── staging/             # 1:1 with source tables, minimal transformation
│   │   ├── _sources.yml     # Source definitions
│   │   ├── _staging.yml     # Model tests and docs
│   │   ├── stg_orders.sql
│   │   └── stg_customers.sql
│   ├── intermediate/        # Business logic, joins
│   │   ├── int_orders_joined.sql
│   │   └── _int.yml
│   └── marts/               # Final models for consumption
│       ├── core/
│       │   ├── dim_customers.sql
│       │   └── fct_orders.sql
│       └── marketing/
│           └── fct_customer_lifetime_value.sql
├── macros/                  # Reusable SQL logic
├── tests/                   # Custom data tests
├── seeds/                   # Static reference data (CSV)
├── snapshots/               # Type 2 SCD snapshots
└── analyses/                # Ad-hoc queries (not materialized)
```

## Model Materialization Strategies

```sql
-- Materialization options: table, view, incremental, ephemeral

-- View (default) — recomputed every query
{{ config(materialized='view') }}

-- Table — full rebuild each run
{{ config(materialized='table') }}

-- Incremental — only process new rows
{{ config(
    materialized='incremental',
    unique_key='order_id',
    incremental_strategy='merge'  -- or 'append', 'delete+insert'
) }}

SELECT
    order_id,
    customer_id,
    order_date,
    total_amount
FROM {{ source('raw', 'orders') }}
{% if is_incremental() %}
  WHERE order_date > (SELECT MAX(order_date) FROM {{ this }})
{% endif %}

-- Ephemeral — CTE, not materialized in warehouse
{{ config(materialized='ephemeral') }}
```

## Naming Conventions

| Prefix | Layer        | Example              | Description                    |
|--------|-------------|---------------------|--------------------------------|
| `stg_` | Staging      | `stg_orders`        | Clean source data, 1:1 source  |
| `int_` | Intermediate | `int_orders_joined` | Business logic, intermediate   |
| `fct_` | Fact         | `fct_orders`        | Measurable events/transactions |
| `dim_` | Dimension    | `dim_customers`     | Descriptive attributes         |
| `rpt_` | Report       | `rpt_sales_summary` | Final reporting layer          |

## Testing

```yaml
# models/staging/_staging.yml
version: 2

models:
  - name: stg_orders
    description: "Staged orders from the raw source"
    columns:
      - name: order_id
        description: "Primary key"
        tests:
          - unique
          - not_null
      - name: customer_id
        tests:
          - not_null
          - relationships:
              to: ref('stg_customers')
              field: customer_id
      - name: status
        tests:
          - accepted_values:
              values: ['pending', 'shipped', 'delivered', 'cancelled']
      - name: amount
        tests:
          - not_null
          - dbt_utils.expression_is_true:
              expression: ">= 0"
```

### Custom Tests
```sql
-- tests/assert_orders_total_positive.sql
SELECT
    order_id,
    total_amount
FROM {{ ref('fct_orders') }}
WHERE total_amount < 0
```

## Sources and Freshness

```yaml
# models/staging/_sources.yml
version: 2

sources:
  - name: raw
    database: my_db
    schema: raw
    freshness:
      warn_after: {count: 12, period: hour}
      error_after: {count: 24, period: hour}
    loaded_at_field: _loaded_at

    tables:
      - name: orders
        description: "Raw orders from transactional system"
        freshness:
          warn_after: {count: 1, period: hour}
        columns:
          - name: id
            tests:
              - unique
              - not_null
```

## Macros

```sql
-- macros/generate_surrogate_key.sql
{% macro generate_surrogate_key(field_list) %}
    {{ dbt_utils.generate_surrogate_key(field_list) }}
{% endmacro %}

-- macros/cents_to_dollars.sql
{% macro cents_to_dollars(column_name, scale=2) %}
    ({{ column_name }} / 100)::NUMERIC(16, {{ scale }})
{% endmacro %}

-- Usage in model
SELECT
    {{ generate_surrogate_key(['order_id', 'line_item_id']) }} as surrogate_key,
    {{ cents_to_dollars('amount_cents') }} as amount_dollars
FROM {{ source('raw', 'order_items') }}
```

## Snapshots (SCD Type 2)

```sql
-- snapshots/customer_snapshot.sql
{% snapshot customer_snapshot %}

{{
    config(
        target_schema='snapshots',
        unique_key='customer_id',
        strategy='timestamp',
        updated_at='updated_at',
        invalidate_hard_deletes=True
    )
}}

SELECT * FROM {{ source('raw', 'customers') }}

{% endsnapshot %}
```

## dbt_project.yml Configuration

```yaml
name: 'my_project'
version: '1.0.0'
config-version: 2

profile: 'my_profile'

model-paths: ["models"]
test-paths: ["tests"]
seed-paths: ["seeds"]
macro-paths: ["macros"]
snapshot-paths: ["snapshots"]

models:
  my_project:
    staging:
      +materialized: view
      +schema: staging
    intermediate:
      +materialized: ephemeral
    marts:
      +materialized: table
      core:
        +schema: core
      marketing:
        +schema: marketing

vars:
  start_date: '2020-01-01'
```

## CI/CD Best Practices

```bash
# Run only changed models and their downstream dependencies
dbt build --select state:modified+

# Slim CI — compare against production state
dbt build --select state:modified+ --defer --state prod-run-artifacts/

# Run tests only
dbt test --select tag:critical

# Generate and serve docs
dbt docs generate
dbt docs serve
```

## Performance Tips

1. **Use incremental models** for large tables (millions+ rows)
2. **Cluster/partition** on filter columns in the warehouse
3. **Avoid cross-database joins** — bring data to the same database first
4. **Use `{{ ref() }}` not hardcoded table names** — enables lineage
5. **Limit ephemeral models** — they become CTEs and can't be indexed
6. **Profile slow queries** with `dbt debug` and warehouse query history
