# Data Engineering Fundamentals

## What is Data Engineering?

Data engineering is the practice of designing, building, and maintaining the infrastructure and systems that enable data collection, storage, processing, and analysis at scale. Data engineers build pipelines that transform raw data into formats useful for data scientists, analysts, and business stakeholders.

## Core Concepts

### Data Pipelines
A data pipeline is a series of data processing steps. Data flows from source systems through transformations to destination systems (data warehouses, lakes, or marts).

**Types of pipelines:**
- **Batch pipelines**: Process data in large chunks at scheduled intervals (hourly, daily)
- **Streaming pipelines**: Process data in real-time as events occur (millisecond latency)
- **Micro-batch pipelines**: Hybrid approach — small batches at high frequency (Spark Structured Streaming)

### ETL vs ELT

**ETL (Extract, Transform, Load):**
1. Extract data from sources
2. Transform data (clean, join, aggregate) in a staging area
3. Load transformed data into the destination
- Used when transformation requires significant compute not available in the warehouse
- Traditional approach (pre-cloud data warehouses)

**ELT (Extract, Load, Transform):**
1. Extract data from sources
2. Load raw data directly into the destination
3. Transform data inside the warehouse using SQL
- Preferred in modern cloud warehouses (Snowflake, BigQuery, Redshift)
- Faster to get data into the warehouse; transformations are versioned with dbt
- Leverages warehouse compute (often cheaper and more scalable)

## Data Storage Concepts

### Data Warehouse
A central repository optimized for analytical queries. Data is structured, integrated, and historical.
- Columnar storage for fast aggregations
- Examples: Snowflake, Google BigQuery, Amazon Redshift, Azure Synapse

### Data Lake
A storage repository holding raw data in native format (structured, semi-structured, unstructured).
- Cheaper storage (S3, ADLS, GCS)
- Schema-on-read (flexible but requires governance)
- Good for ML/AI workloads

### Data Lakehouse
Combines the best of data warehouse (ACID transactions, schema enforcement) and data lake (low-cost storage, open formats).
- Examples: Delta Lake, Apache Iceberg, Apache Hudi
- Supports both BI queries and ML workloads

## File Formats

| Format  | Best For                          | Compression | Columnar |
|---------|-----------------------------------|-------------|----------|
| Parquet | Analytics, Spark, data warehouses | Excellent   | Yes      |
| ORC     | Hive workloads                    | Excellent   | Yes      |
| Avro    | Row-based, schema evolution, Kafka | Good       | No       |
| JSON    | APIs, flexibility                 | Moderate    | No       |
| CSV     | Simple interchange, small data    | Poor        | No       |
| Delta   | ACID transactions, time travel    | Excellent   | Yes      |

**Best Practice**: Use Parquet or Delta Lake for analytical workloads. Avoid CSV for large datasets.

## Data Modeling

### Star Schema
- Central fact table surrounded by dimension tables
- Denormalized for query performance
- Ideal for OLAP queries and BI tools

### Snowflake Schema
- Normalized dimension tables
- Reduces redundancy but increases join complexity

### Data Vault
- Scalable, auditable modeling for enterprise data warehouses
- Hub (business keys), Link (relationships), Satellite (attributes)

## Data Quality

Data quality dimensions:
1. **Completeness**: No missing values where required
2. **Accuracy**: Data reflects reality
3. **Consistency**: Same data across systems
4. **Timeliness**: Data available when needed
5. **Uniqueness**: No duplicates
6. **Validity**: Data conforms to defined formats/rules

## Orchestration

Data orchestration tools schedule, monitor, and manage pipeline dependencies.
- **Apache Airflow**: Python-based DAGs, most widely adopted
- **Prefect**: Modern Python orchestration, easier testing
- **Dagster**: Asset-centric orchestration
- **dbt**: Transformation-focused orchestration

## Best Practices

1. **Idempotency**: Running a pipeline multiple times produces the same result
2. **Incremental loading**: Only process new/changed data, not full refreshes
3. **Data lineage**: Track where data comes from and how it transforms
4. **Schema evolution**: Handle changes to source schemas gracefully
5. **Monitoring**: Alert on failures, SLA breaches, data quality anomalies
6. **Documentation**: Document every table, column, and pipeline
7. **Testing**: Unit tests, integration tests, and data quality tests
8. **Version control**: All pipeline code and SQL in Git
