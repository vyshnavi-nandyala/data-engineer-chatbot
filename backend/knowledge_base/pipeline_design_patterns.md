# Data Pipeline Design Patterns

## Core Pipeline Patterns

### 1. Lambda Architecture
Combines batch and streaming for low-latency + high-accuracy results.

```
Sources → Batch Layer (Spark/Hadoop) → Batch Views
        ↓
        Speed Layer (Kafka/Flink) → Real-time Views → Serving Layer → Queries
```

**When to use:**
- Need both real-time and historical analysis
- Can tolerate eventual consistency

**Drawbacks:** Complexity of maintaining two code paths. Consider Kappa architecture instead.

### 2. Kappa Architecture
Streaming-only; reprocess historical data by replaying the stream.

```
Sources → Event Stream (Kafka) → Stream Processing (Flink/Spark Streaming) → Serving Layer
```

**When to use:**
- When you can represent all data as a stream
- Simpler operations team preference

### 3. Medallion Architecture (Bronze-Silver-Gold)

The most popular modern data lakehouse pattern:

```
Source Systems → Bronze (Raw) → Silver (Cleaned) → Gold (Aggregated) → BI/ML
```

**Bronze Layer (Raw Zone):**
```python
# Land data exactly as-is from source
# Add metadata columns
df_bronze = df_raw.withColumns({
    '_ingested_at': current_timestamp(),
    '_source_file': lit(source_file),
    '_source_system': lit('orders_api'),
})
df_bronze.write.format('delta').mode('append').save('s3://lake/bronze/orders/')
```

**Silver Layer (Cleansed Zone):**
```python
# Clean, deduplicate, type-cast
df_silver = (df_bronze
    .dropDuplicates(['order_id'])
    .filter(col('order_id').isNotNull())
    .withColumn('amount', col('amount').cast('decimal(10,2)'))
    .withColumn('order_date', to_date(col('order_date_str'), 'yyyy-MM-dd'))
    .drop('order_date_str', '_source_file')
)
df_silver.write.format('delta').mode('overwrite').save('s3://lake/silver/orders/')
```

**Gold Layer (Business Zone):**
```python
# Domain-specific, aggregated, ready for consumption
df_gold = (df_silver
    .join(df_customers, 'customer_id')
    .groupBy('customer_id', 'customer_name', window('order_date', '1 month'))
    .agg(
        sum('amount').alias('monthly_revenue'),
        count('order_id').alias('order_count'),
    )
)
df_gold.write.format('delta').mode('overwrite').save('s3://lake/gold/monthly_revenue/')
```

### 4. Event-Driven Pipeline

```python
# Producer: application emits events
from kafka import KafkaProducer
import json

producer = KafkaProducer(
    bootstrap_servers=['kafka:9092'],
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

producer.send('order-events', {
    'event_type': 'ORDER_PLACED',
    'order_id': '123',
    'customer_id': '456',
    'amount': 99.99,
    'timestamp': '2024-01-15T10:30:00Z'
})

# Consumer: pipeline reacts to events
from kafka import KafkaConsumer

consumer = KafkaConsumer(
    'order-events',
    bootstrap_servers=['kafka:9092'],
    group_id='order-processor',
    auto_offset_reset='earliest'
)

for message in consumer:
    event = json.loads(message.value)
    process_order_event(event)
```

### 5. Change Data Capture (CDC)

Capture database changes in real-time without polling.

```yaml
# Debezium connector config (captures MySQL changes)
name: mysql-orders-connector
config:
  connector.class: io.debezium.connector.mysql.MySqlConnector
  database.hostname: mysql-host
  database.port: 3306
  database.user: debezium_user
  database.password: ${MYSQL_PASSWORD}
  database.server.name: orders_db
  table.include.list: orders_db.orders,orders_db.customers
  database.history.kafka.bootstrap.servers: kafka:9092
  database.history.kafka.topic: schema-changes.orders_db
```

CDC events look like:
```json
{
  "op": "u",  // u=update, i=insert, d=delete, r=read(snapshot)
  "before": {"order_id": 123, "status": "pending"},
  "after": {"order_id": 123, "status": "shipped"},
  "ts_ms": 1705312200000,
  "source": {"table": "orders", "db": "orders_db"}
}
```

## Incremental Processing Patterns

### Watermark Pattern
```python
# Track last processed timestamp
def get_watermark(conn, table: str) -> str:
    result = conn.execute(
        "SELECT MAX(processed_at) FROM pipeline_state WHERE table_name = %s",
        (table,)
    )
    return result.fetchone()[0] or '1970-01-01'

def update_watermark(conn, table: str, watermark: str):
    conn.execute("""
        INSERT INTO pipeline_state (table_name, processed_at)
        VALUES (%s, %s)
        ON CONFLICT (table_name) DO UPDATE SET processed_at = EXCLUDED.processed_at
    """, (table, watermark))

# Usage
watermark = get_watermark(conn, 'orders')
new_data = fetch_since(watermark)  # Only new records
process(new_data)
update_watermark(conn, 'orders', new_data['updated_at'].max())
```

### Partition-Based Incremental
```python
from datetime import date, timedelta

def get_date_partitions_to_process(start: date, end: date):
    """Return list of date partitions that need processing."""
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]

def process_partition(partition_date: date):
    df = spark.read.parquet(f's3://raw/orders/dt={partition_date}/')
    # ... transform
    df.write.mode('overwrite').parquet(f's3://processed/orders/dt={partition_date}/')
```

## Reliability Patterns

### Circuit Breaker
```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import requests

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=60),
    retry=retry_if_exception_type((requests.Timeout, requests.ConnectionError))
)
def call_external_api(url: str) -> dict:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()
```

### Dead Letter Queue
```python
def process_message(message: dict) -> None:
    try:
        result = transform(message)
        write_to_warehouse(result)
    except ValidationError as e:
        # Recoverable: fix and retry
        send_to_dlq(message, error=str(e), retry=True)
    except Exception as e:
        # Unrecoverable: manual review
        send_to_dlq(message, error=str(e), retry=False)
        logger.error(f"Unrecoverable error for message {message['id']}: {e}")

def send_to_dlq(message: dict, error: str, retry: bool):
    dlq_record = {
        **message,
        'dlq_error': error,
        'dlq_timestamp': datetime.utcnow().isoformat(),
        'dlq_retry': retry,
    }
    dlq_queue.put(dlq_record)
```

## Testing Patterns

### Pipeline Testing Strategy
```python
import pytest
from unittest.mock import patch

def test_transform_orders():
    """Unit test: test transformation logic in isolation."""
    input_data = [{'order_id': 1, 'amount': '99.99', 'status': 'PENDING'}]
    expected = [{'order_id': 1, 'amount': 99.99, 'status': 'pending'}]
    
    result = transform_orders(input_data)
    assert result == expected

def test_pipeline_integration(mock_s3, mock_snowflake):
    """Integration test: test full pipeline with mocked external services."""
    mock_s3.put_object(Bucket='test', Key='raw/orders.json', Body=b'[{"id":1}]')
    
    run_pipeline(source='s3://test/raw/orders.json', dest='snowflake://test/orders')
    
    rows = mock_snowflake.execute('SELECT * FROM orders').fetchall()
    assert len(rows) == 1
```

## Monitoring and Observability

```python
import time
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class PipelineMetrics:
    pipeline_name: str
    start_time: float = field(default_factory=time.time)
    records_read: int = 0
    records_written: int = 0
    records_failed: int = 0
    errors: list = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return time.time() - self.start_time

    @property
    def success_rate(self) -> float:
        total = self.records_read
        if total == 0:
            return 1.0
        return (total - self.records_failed) / total

    def emit(self):
        """Send metrics to CloudWatch/Datadog/Prometheus."""
        print(f"Pipeline: {self.pipeline_name}")
        print(f"Duration: {self.duration_seconds:.2f}s")
        print(f"Records: {self.records_read} read, {self.records_written} written")
        print(f"Success rate: {self.success_rate:.2%}")
```
