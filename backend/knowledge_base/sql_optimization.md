# SQL Optimization Guide for Data Engineers

## Query Execution Order

Understanding SQL execution order is key to optimization:

```
FROM → JOIN → WHERE → GROUP BY → HAVING → SELECT → DISTINCT → ORDER BY → LIMIT
```

**Implication**: WHERE filters happen before SELECT, so you can't use column aliases in WHERE. Use HAVING for post-aggregation filters.

## Indexing Strategy

### When to Add Indexes
- **Primary keys**: Always indexed automatically
- **Foreign keys**: Index for JOIN performance
- **Frequently filtered columns**: WHERE, JOIN ON
- **Columns used in ORDER BY with LIMIT**

### Index Types
```sql
-- B-tree (default, most versatile)
CREATE INDEX idx_orders_customer ON orders(customer_id);

-- Composite index (order matters!)
CREATE INDEX idx_orders_date_status ON orders(order_date, status);

-- Partial index (filter to reduce size)
CREATE INDEX idx_active_users ON users(email) WHERE is_active = TRUE;

-- Covering index (includes all needed columns)
CREATE INDEX idx_orders_covering ON orders(customer_id) INCLUDE (order_date, amount);
```

### Index Best Practices
1. Put the most selective column first in composite indexes
2. Indexes slow down writes (INSERT/UPDATE/DELETE)
3. Use `EXPLAIN` to verify indexes are used
4. Don't over-index — each index has storage and maintenance cost

## Query Optimization Techniques

### 1. Avoid SELECT *
```sql
-- Slow: Transfers all columns across network
SELECT * FROM orders JOIN customers ON orders.customer_id = customers.id;

-- Fast: Only fetch needed columns
SELECT o.order_id, o.amount, c.name, c.email
FROM orders o
JOIN customers c ON o.customer_id = c.id;
```

### 2. Filter Early (Push Predicates Down)
```sql
-- Slow: Joins first, then filters
SELECT *
FROM orders o
JOIN order_items oi ON o.id = oi.order_id
WHERE o.created_date >= '2024-01-01';

-- Fast: Filter before joining (subquery/CTE)
WITH recent_orders AS (
    SELECT id FROM orders WHERE created_date >= '2024-01-01'
)
SELECT *
FROM recent_orders ro
JOIN order_items oi ON ro.id = oi.order_id;
```

### 3. Use EXISTS Instead of IN (for large sets)
```sql
-- Slower with large subquery
SELECT * FROM customers
WHERE customer_id IN (SELECT customer_id FROM orders WHERE status = 'active');

-- Faster: stops at first match
SELECT * FROM customers c
WHERE EXISTS (
    SELECT 1 FROM orders o
    WHERE o.customer_id = c.customer_id AND o.status = 'active'
);
```

### 4. Avoid Functions on Indexed Columns
```sql
-- Bad: Function prevents index use
WHERE YEAR(order_date) = 2024
WHERE UPPER(email) = 'USER@EXAMPLE.COM'
WHERE amount * 1.1 > 100

-- Good: Sargable predicates (can use index)
WHERE order_date >= '2024-01-01' AND order_date < '2025-01-01'
WHERE email = LOWER('USER@EXAMPLE.COM')
WHERE amount > 90.91
```

### 5. Window Functions vs Subqueries
```sql
-- Slow: Correlated subquery (N+1 problem)
SELECT
    order_id,
    amount,
    (SELECT AVG(amount) FROM orders o2 WHERE o2.customer_id = o.customer_id) as avg_amount
FROM orders o;

-- Fast: Window function (single pass)
SELECT
    order_id,
    amount,
    AVG(amount) OVER (PARTITION BY customer_id) as avg_amount
FROM orders;
```

### 6. CTEs vs Subqueries vs Temp Tables
```sql
-- CTE: Readable, may or may not materialize (optimizer decides)
WITH ranked_orders AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY amount DESC) as rn
    FROM orders
)
SELECT * FROM ranked_orders WHERE rn = 1;

-- Temp table: Always materializes, useful for reuse
CREATE TEMP TABLE ranked_orders AS
SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY amount DESC) as rn
FROM orders;

SELECT * FROM ranked_orders WHERE rn = 1;
DROP TABLE ranked_orders;
```

## Aggregation Optimization

```sql
-- Pre-aggregate before joining
WITH order_totals AS (
    SELECT customer_id, COUNT(*) as order_count, SUM(amount) as total_amount
    FROM orders
    GROUP BY customer_id
)
SELECT c.name, ot.order_count, ot.total_amount
FROM customers c
JOIN order_totals ot ON c.id = ot.customer_id;

-- Use ROLLUP for multi-level aggregations
SELECT
    region,
    product_category,
    SUM(revenue) as total_revenue
FROM sales
GROUP BY ROLLUP(region, product_category);
```

## Partitioning

```sql
-- Range partitioning (common for time-series)
CREATE TABLE orders (
    order_id BIGINT,
    order_date DATE,
    amount DECIMAL(10,2)
) PARTITION BY RANGE (order_date);

CREATE TABLE orders_2024_q1 PARTITION OF orders
    FOR VALUES FROM ('2024-01-01') TO ('2024-04-01');

-- Always filter on partition key!
SELECT * FROM orders WHERE order_date >= '2024-01-01';  -- Partition pruning
SELECT * FROM orders WHERE amount > 100;                 -- Full scan!
```

## Snowflake-Specific Optimization

```sql
-- Use SAMPLE for quick exploratory queries
SELECT * FROM large_table SAMPLE (1000 ROWS);
SELECT * FROM large_table SAMPLE (1 PERCENT);

-- QUALIFY for window function filters (cleaner than subquery)
SELECT customer_id, order_id, amount
FROM orders
QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY amount DESC) = 1;

-- Use ILIKE for case-insensitive search (Snowflake)
SELECT * FROM customers WHERE email ILIKE '%@gmail.com';

-- Flatten JSON/VARIANT
SELECT
    order_id,
    f.value:product_name::STRING as product,
    f.value:quantity::INT as qty
FROM orders,
LATERAL FLATTEN(input => items_json) f;
```

## EXPLAIN / Query Plans

```sql
-- PostgreSQL
EXPLAIN ANALYZE SELECT * FROM orders WHERE customer_id = 123;

-- Key things to look for:
-- Seq Scan vs Index Scan (prefer Index for selective queries)
-- Nested Loop vs Hash Join vs Merge Join
-- Estimated vs Actual rows (large differences = stale statistics)
-- Sort operations (expensive if spilling to disk)

-- Snowflake
EXPLAIN SELECT * FROM orders WHERE customer_id = 123;
-- Look for: partitionsTotal vs partitionsAssigned (pruning efficiency)

-- BigQuery
-- Use Query Execution Plan in console
-- Key: stage-by-stage breakdown, data shuffled, slot time
```

## Anti-Patterns to Avoid

| Anti-Pattern | Problem | Solution |
|-------------|---------|----------|
| `SELECT *` | Over-fetches data | Select only needed columns |
| `NOT IN` with nulls | Returns empty if subquery has NULL | Use `NOT EXISTS` |
| Implicit type casting | Prevents index use | Explicit CAST() |
| OR in WHERE | Hard to index | Use UNION ALL |
| Wildcard at start `LIKE '%text'` | Can't use B-tree index | Reverse index or full-text search |
| Cursor in loops | Row-by-row processing | Set-based operations |
| Missing JOIN condition | Cartesian product | Always verify JOIN keys |
