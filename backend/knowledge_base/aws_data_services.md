# AWS Data Services Guide

## Core AWS Data Stack

### Amazon S3 — The Data Lake Foundation

S3 is the backbone of AWS data architecture. Every data pipeline starts and ends here.

```python
import boto3

s3 = boto3.client('s3')

# Upload data
s3.upload_file('local_data.parquet', 'my-data-lake', 'raw/orders/2024-01-15/orders.parquet')

# Read with pandas
import pandas as pd
df = pd.read_parquet('s3://my-data-lake/raw/orders/2024-01-15/orders.parquet')

# List objects with prefix
paginator = s3.get_paginator('list_objects_v2')
for page in paginator.paginate(Bucket='my-data-lake', Prefix='raw/orders/'):
    for obj in page.get('Contents', []):
        print(obj['Key'])
```

**S3 Best Practices:**
- Partition data by date: `s3://bucket/table/year=2024/month=01/day=15/`
- Use Parquet or ORC (columnar formats) for analytics
- Enable versioning for critical datasets
- Use S3 Intelligent Tiering for variable access patterns
- Lifecycle policies to move old data to Glacier

### Amazon Redshift — Cloud Data Warehouse

```sql
-- Redshift distribution styles
CREATE TABLE orders (
    order_id BIGINT,
    customer_id INT,
    order_date DATE,
    amount DECIMAL(10,2)
)
DISTKEY(customer_id)    -- Distribute by customer_id
SORTKEY(order_date);    -- Sort by order_date for range queries

-- Redshift Spectrum (query S3 directly)
CREATE EXTERNAL TABLE spectrum_schema.raw_orders (
    order_id BIGINT,
    amount DECIMAL(10,2)
)
STORED AS PARQUET
LOCATION 's3://my-data-lake/raw/orders/';

-- COPY from S3 (bulk load)
COPY orders
FROM 's3://my-bucket/orders/'
IAM_ROLE 'arn:aws:iam::123456789:role/RedshiftS3Role'
FORMAT AS PARQUET;
```

### AWS Glue — ETL and Catalog

**AWS Glue Catalog** — Centralized metadata repository:
```python
import boto3

glue = boto3.client('glue')

# Get table metadata
response = glue.get_table(DatabaseName='my_db', Name='orders')
print(response['Table']['StorageDescriptor']['Columns'])

# Create/update table
glue.create_table(
    DatabaseName='my_db',
    TableInput={
        'Name': 'orders',
        'StorageDescriptor': {
            'Columns': [
                {'Name': 'order_id', 'Type': 'bigint'},
                {'Name': 'amount', 'Type': 'decimal(10,2)'},
            ],
            'Location': 's3://my-bucket/orders/',
            'InputFormat': 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat',
            'OutputFormat': 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat',
            'SerdeInfo': {'SerializationLibrary': 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'},
        },
        'PartitionKeys': [{'Name': 'dt', 'Type': 'string'}],
    }
)
```

**AWS Glue ETL Job (PySpark):**
```python
import sys
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job

args = getResolvedOptions(sys.argv, ['JOB_NAME'])
sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

# Read from Glue Catalog
datasource = glueContext.create_dynamic_frame.from_catalog(
    database='my_db',
    table_name='raw_orders'
)

# Transform
transformed = ApplyMapping.apply(
    frame=datasource,
    mappings=[
        ('order_id', 'long', 'order_id', 'long'),
        ('amount', 'double', 'amount', 'double'),
    ]
)

# Write to S3 as Parquet
glueContext.write_dynamic_frame.from_options(
    frame=transformed,
    connection_type='s3',
    connection_options={'path': 's3://my-bucket/processed/orders/'},
    format='parquet'
)

job.commit()
```

### Amazon Kinesis — Real-time Streaming

```python
import boto3
import json

kinesis = boto3.client('kinesis', region_name='us-east-1')

# Produce events
def send_event(order_data: dict):
    kinesis.put_record(
        StreamName='orders-stream',
        Data=json.dumps(order_data),
        PartitionKey=str(order_data['customer_id'])
    )

# Kinesis Data Firehose — S3 delivery (no consumer code needed)
# Events → Firehose → S3 (batched, compressed)

# Kinesis Data Analytics (Apache Flink) for real-time processing
# SQL on streaming data
```

### Amazon EMR — Managed Spark/Hadoop

```python
import boto3

emr = boto3.client('emr', region_name='us-east-1')

response = emr.run_job_flow(
    Name='Daily ETL Job',
    ReleaseLabel='emr-6.15.0',
    Instances={
        'MasterInstanceType': 'm5.xlarge',
        'SlaveInstanceType': 'm5.2xlarge',
        'InstanceCount': 5,
        'Ec2KeyName': 'my-key',
    },
    Applications=[{'Name': 'Spark'}, {'Name': 'Hadoop'}],
    Steps=[{
        'Name': 'Run ETL',
        'ActionOnFailure': 'TERMINATE_CLUSTER',
        'HadoopJarStep': {
            'Jar': 'command-runner.jar',
            'Args': ['spark-submit', '--deploy-mode', 'cluster',
                     's3://my-bucket/scripts/etl_job.py',
                     '--date', '2024-01-15'],
        },
    }],
    AutoTerminate=True,
    ServiceRole='EMR_DefaultRole',
    JobFlowRole='EMR_EC2_DefaultRole',
)
```

## AWS Lambda for Data Processing

```python
import json
import boto3
import pandas as pd

def lambda_handler(event, context):
    """Triggered by S3 event when new file arrives."""
    s3 = boto3.client('s3')
    
    bucket = event['Records'][0]['s3']['bucket']['name']
    key = event['Records'][0]['s3']['object']['key']
    
    # Read and process
    df = pd.read_parquet(f's3://{bucket}/{key}')
    
    # Transform
    df['processed_at'] = pd.Timestamp.now()
    df = df.dropna(subset=['order_id'])
    
    # Write back
    output_key = key.replace('raw/', 'processed/')
    df.to_parquet(f's3://my-bucket/{output_key}', index=False)
    
    return {'statusCode': 200, 'records_processed': len(df)}
```

## AWS Step Functions — Pipeline Orchestration

```json
{
  "Comment": "ETL Pipeline",
  "StartAt": "ValidateInput",
  "States": {
    "ValidateInput": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:123456789:function:ValidateInput",
      "Next": "RunGlueJob"
    },
    "RunGlueJob": {
      "Type": "Task",
      "Resource": "arn:aws:states:::glue:startJobRun.sync",
      "Parameters": {"JobName": "my-etl-job"},
      "Next": "UpdateCatalog",
      "Catch": [{
        "ErrorEquals": ["States.ALL"],
        "Next": "SendFailureAlert"
      }]
    },
    "UpdateCatalog": {"Type": "Task", "Resource": "...", "End": true},
    "SendFailureAlert": {"Type": "Task", "Resource": "...", "End": true}
  }
}
```

## Cost Optimization Tips

1. **S3**: Use Intelligent Tiering, delete incomplete multipart uploads
2. **Redshift**: Use Reserved Instances, pause clusters when idle
3. **Glue**: Use job bookmarks for incremental processing
4. **EMR**: Use Spot Instances for worker nodes (60-70% savings)
5. **Kinesis**: Right-size shard count based on throughput
6. **Lambda**: Optimize memory and timeout settings
