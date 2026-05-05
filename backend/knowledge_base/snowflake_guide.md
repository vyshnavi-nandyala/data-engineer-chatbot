# Snowflake Data Platform Guide

## Architecture Overview

Snowflake is a cloud-native data warehouse with a unique multi-cluster shared data architecture separating storage, compute, and cloud services.

**Three Layers:**
1. **Cloud Services Layer**: Query optimization, metadata, security, authentication
2. **Query Processing Layer**: Virtual warehouses (compute clusters)
3. **Database Storage Layer**: Compressed columnar data in cloud object storage

## Virtual Warehouses

Virtual warehouses are clusters of compute resources. They are independent and can be scaled independently.

```sql
-- Create a warehouse
CREATE WAREHOUSE my_wh
  WAREHOUSE_SIZE = 'SMALL'
  AUTO_SUSPEND = 60       -- suspend after 60 seconds idle
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;

-- Resize on the fly (no downtime)
ALTER WAREHOUSE my_wh SET WAREHOUSE_SIZE = 'LARGE';

-- Multi-cluster for concurrency
ALTER WAREHOUSE my_wh SET
  MIN_CLUSTER_COUNT = 1
  MAX_CLUSTER_COUNT = 5
  SCALING_POLICY = 'ECONOMY';
```

**Warehouse Sizes and Credits/Hour:**
| Size   | Credits/hr | Nodes |
|--------|-----------|-------|
| XS     | 1         | 1     |
| S      | 2         | 2     |
| M      | 4         | 4     |
| L      | 8         | 8     |
| XL     | 16        | 16    |
| 2XL    | 32        | 32    |

## Key Features

### Time Travel
Access historical data without backups:
```sql
-- Query data as of 1 hour ago
SELECT * FROM orders AT (OFFSET => -3600);

-- Query data as of a specific timestamp
SELECT * FROM orders AT (TIMESTAMP => '2024-01-15 10:00:00'::TIMESTAMP);

-- Restore a dropped table
UNDROP TABLE orders;

-- Clone a table at a point in time
CREATE TABLE orders_backup CLONE orders
  AT (TIMESTAMP => '2024-01-15 10:00:00'::TIMESTAMP);
```

### Zero-Copy Cloning
Instantly clone databases, schemas, or tables without copying data:
```sql
CREATE DATABASE dev_db CLONE prod_db;
CREATE SCHEMA dev_schema CLONE prod_schema;
CREATE TABLE orders_copy CLONE orders;
```

### Data Sharing
Share live data across Snowflake accounts without copying:
```sql
CREATE SHARE sales_share;
GRANT USAGE ON DATABASE sales_db TO SHARE sales_share;
GRANT SELECT ON ALL TABLES IN SCHEMA sales_db.public TO SHARE sales_share;
ALTER SHARE sales_share ADD ACCOUNTS = partner_account;
```

### Streams and Tasks (CDC)
```sql
-- Create a stream for CDC
CREATE STREAM orders_stream ON TABLE orders;

-- Query the stream
SELECT * FROM orders_stream WHERE METADATA$ACTION = 'INSERT';

-- Create a task to process stream
CREATE TASK process_orders
  WAREHOUSE = my_wh
  SCHEDULE = '5 minute'
WHEN
  SYSTEM$STREAM_HAS_DATA('orders_stream')
AS
  INSERT INTO orders_processed
  SELECT * FROM orders_stream WHERE METADATA$ACTION = 'INSERT';
```

## Performance Optimization

### Clustering Keys
```sql
-- Add clustering key to large tables
ALTER TABLE orders CLUSTER BY (order_date, customer_id);

-- Check clustering depth
SELECT SYSTEM$CLUSTERING_INFORMATION('orders', '(order_date, customer_id)');
```

### Result Caching
- Snowflake caches query results for 24 hours
- Same query with same data returns instantly
- Disable for benchmarking: `ALTER SESSION SET USE_CACHED_RESULT = FALSE;`

### Query Optimization Tips
```sql
-- Use LIMIT for exploration
SELECT * FROM large_table LIMIT 100;

-- Avoid SELECT * in production
SELECT id, name, created_at FROM customers;

-- Use QUALIFY instead of subquery for window functions
SELECT * FROM orders
QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC) = 1;

-- Use FLATTEN for semi-structured data
SELECT f.value:name::STRING as product_name
FROM orders, LATERAL FLATTEN(input => items) f;
```

### Micro-partition Pruning
- Snowflake stores data in micro-partitions (50-500MB compressed)
- Filter on clustering columns to enable partition pruning
- Use `EXPLAIN` to see how many partitions are scanned

## Loading Data

### COPY INTO (Bulk Load)
```sql
-- Stage a file
PUT file:///local/path/data.csv @my_stage;

-- Load from stage
COPY INTO orders
FROM @my_stage/data.csv
FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"');

-- Load from S3
COPY INTO orders
FROM 's3://my-bucket/data/'
CREDENTIALS = (AWS_KEY_ID = '...' AWS_SECRET_KEY = '...')
FILE_FORMAT = (TYPE = PARQUET);
```

### Snowpipe (Continuous Loading)
```sql
CREATE PIPE orders_pipe
  AUTO_INGEST = TRUE
AS
COPY INTO orders FROM @orders_stage;
```

## Security Best Practices

1. **Use role hierarchy**: SYSADMIN > custom roles > functional roles
2. **Never use ACCOUNTADMIN for daily work**
3. **Enable MFA for all users**
4. **Network policies**: Restrict access by IP
5. **Column-level security**: Dynamic data masking for PII
6. **Row-level security**: Row access policies
7. **Encryption**: All data encrypted at rest and in transit

```sql
-- Dynamic data masking
CREATE MASKING POLICY email_mask AS (val STRING) RETURNS STRING ->
  CASE
    WHEN CURRENT_ROLE() IN ('ANALYST') THEN '****@****.com'
    ELSE val
  END;

ALTER TABLE customers MODIFY COLUMN email SET MASKING POLICY email_mask;
```

## Cost Optimization

1. **Auto-suspend warehouses**: Set `AUTO_SUSPEND = 60` for dev, `300` for prod
2. **Right-size warehouses**: Start small, scale up only when needed
3. **Use resource monitors**: Set credit quotas and alerts
4. **Avoid full table scans**: Use clustering and filters
5. **Leverage result cache**: Don't disable unless benchmarking
6. **Use Snowpark**: Push computation to Snowflake instead of pulling data out

```sql
-- Resource monitor
CREATE RESOURCE MONITOR monthly_limit
  WITH CREDIT_QUOTA = 1000
  FREQUENCY = MONTHLY
  START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
    ON 75 PERCENT DO NOTIFY
    ON 90 PERCENT DO SUSPEND
    ON 100 PERCENT DO SUSPEND_IMMEDIATE;
```
