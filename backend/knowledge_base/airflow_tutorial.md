# Apache Airflow Tutorial

## What is Airflow?

Apache Airflow is an open-source platform to programmatically author, schedule, and monitor workflows as Directed Acyclic Graphs (DAGs) of tasks.

**Key Concepts:**
- **DAG** (Directed Acyclic Graph): A collection of tasks with dependencies
- **Task**: A unit of work in a DAG
- **Operator**: A template for a task (PythonOperator, BashOperator, etc.)
- **Sensor**: Waits for an external condition
- **Hook**: Connects to external systems
- **XCom**: Cross-communication between tasks

## Basic DAG Structure

```python
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.utils.dates import days_ago

# Default arguments applied to all tasks
default_args = {
    'owner': 'data-engineering',
    'depends_on_past': False,
    'email': ['alerts@company.com'],
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 3,
    'retry_delay': timedelta(minutes=5),
    'retry_exponential_backoff': True,
    'max_retry_delay': timedelta(minutes=60),
}

with DAG(
    dag_id='example_pipeline',
    default_args=default_args,
    description='Example data pipeline',
    schedule_interval='0 2 * * *',  # 2 AM daily
    start_date=datetime(2024, 1, 1),
    catchup=False,                   # Don't backfill
    tags=['data-engineering', 'example'],
    max_active_runs=1,               # Only one run at a time
) as dag:

    def extract_data(**context):
        # Access execution date
        execution_date = context['ds']
        print(f"Extracting data for {execution_date}")
        # Push result to XCom
        return {'records': 1000, 'source': 'api'}

    def transform_data(**context):
        # Pull from XCom
        ti = context['ti']
        extract_result = ti.xcom_pull(task_ids='extract')
        print(f"Transforming {extract_result['records']} records")

    extract = PythonOperator(
        task_id='extract',
        python_callable=extract_data,
    )

    transform = PythonOperator(
        task_id='transform',
        python_callable=transform_data,
    )

    load = BashOperator(
        task_id='load',
        bash_command='echo "Loading data to warehouse"',
    )

    # Set dependencies
    extract >> transform >> load
```

## Common Operators

### PythonOperator
```python
from airflow.operators.python import PythonOperator

def my_function(param1, param2, **context):
    return f"Result: {param1 + param2}"

task = PythonOperator(
    task_id='my_python_task',
    python_callable=my_function,
    op_kwargs={'param1': 10, 'param2': 20},
)
```

### BranchPythonOperator
```python
from airflow.operators.python import BranchPythonOperator

def choose_branch(**context):
    if context['ds'] == '2024-01-01':
        return 'full_load'
    return 'incremental_load'

branching = BranchPythonOperator(
    task_id='branch',
    python_callable=choose_branch,
)
```

### SnowflakeOperator
```python
from airflow.providers.snowflake.operators.snowflake import SnowflakeOperator

run_query = SnowflakeOperator(
    task_id='run_snowflake_query',
    snowflake_conn_id='snowflake_default',
    sql="""
        INSERT INTO processed_orders
        SELECT * FROM raw_orders
        WHERE created_date = '{{ ds }}'
    """,
)
```

### S3ToSnowflakeOperator
```python
from airflow.providers.snowflake.transfers.s3_to_snowflake import S3ToSnowflakeOperator

load_s3_to_snowflake = S3ToSnowflakeOperator(
    task_id='s3_to_snowflake',
    s3_keys=['data/orders/{{ ds }}/orders.parquet'],
    table='raw_orders',
    schema='RAW',
    stage='my_s3_stage',
    file_format='PARQUET_FORMAT',
    snowflake_conn_id='snowflake_default',
)
```

### Sensors
```python
from airflow.providers.amazon.aws.sensors.s3 import S3KeySensor
from airflow.sensors.external_task import ExternalTaskSensor

# Wait for S3 file
wait_for_file = S3KeySensor(
    task_id='wait_for_s3_file',
    bucket_name='my-bucket',
    bucket_key='data/orders/{{ ds }}/orders.parquet',
    aws_conn_id='aws_default',
    poke_interval=300,     # Check every 5 minutes
    timeout=7200,          # Timeout after 2 hours
    mode='reschedule',     # Release worker slot between checks
)

# Wait for another DAG to complete
wait_for_upstream = ExternalTaskSensor(
    task_id='wait_for_upstream',
    external_dag_id='upstream_pipeline',
    external_task_id='final_task',
    timeout=3600,
    mode='reschedule',
)
```

## Taskflow API (Modern Approach)

```python
from airflow.decorators import dag, task
from datetime import datetime

@dag(
    schedule_interval='@daily',
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['taskflow'],
)
def my_pipeline():

    @task
    def extract() -> dict:
        return {'data': [1, 2, 3], 'count': 3}

    @task
    def transform(data: dict) -> dict:
        processed = [x * 2 for x in data['data']]
        return {'data': processed, 'count': data['count']}

    @task
    def load(data: dict) -> None:
        print(f"Loading {data['count']} records: {data['data']}")

    # Automatically passes XComs
    raw_data = extract()
    processed = transform(raw_data)
    load(processed)

dag_instance = my_pipeline()
```

## Best Practices

### 1. Idempotency
```python
# Good: DELETE then INSERT ensures idempotency
@task
def load_data(execution_date: str):
    conn.execute(f"DELETE FROM table WHERE date = '{execution_date}'")
    conn.execute(f"INSERT INTO table SELECT * FROM staging WHERE date = '{execution_date}'")
```

### 2. Use Connections and Variables
```python
from airflow.models import Variable
from airflow.hooks.base import BaseHook

# Store secrets in Connections, not code
conn = BaseHook.get_connection('my_database')
api_key = Variable.get('my_api_key', deserialize_json=False)
```

### 3. Proper Task Granularity
- One task = one logical unit of work
- Not too fine (overhead) or too coarse (hard to debug)
- Tasks should be retryable independently

### 4. Use `catchup=False` for Production
```python
# Prevent Airflow from backfilling missed runs on deployment
DAG(..., catchup=False)
```

### 5. Dynamic DAG Generation
```python
# Generate DAGs from configuration
configs = [
    {'name': 'sales', 'table': 'sales_orders'},
    {'name': 'returns', 'table': 'return_orders'},
]

for config in configs:
    with DAG(f"pipeline_{config['name']}", ...) as dag:
        # Tasks use config values
        globals()[f"dag_{config['name']}"] = dag
```

## Monitoring and Alerting

```python
from airflow.utils.email import send_email

def on_failure_callback(context):
    subject = f"DAG Failed: {context['dag'].dag_id}"
    html_content = f"""
    <h3>DAG Failure Alert</h3>
    <p>DAG: {context['dag'].dag_id}</p>
    <p>Task: {context['task_instance'].task_id}</p>
    <p>Execution Date: {context['execution_date']}</p>
    <p>Log URL: {context['task_instance'].log_url}</p>
    """
    send_email(['oncall@company.com'], subject, html_content)

# Apply to all tasks in DAG
default_args = {
    'on_failure_callback': on_failure_callback,
}
```

## Cron Schedule Examples

| Schedule      | Meaning                    |
|--------------|----------------------------|
| `@hourly`    | Every hour                  |
| `@daily`     | Once a day at midnight      |
| `@weekly`    | Once a week on Sunday       |
| `0 2 * * *`  | Every day at 2:00 AM        |
| `0 */6 * * *`| Every 6 hours               |
| `0 9 * * 1-5`| Weekdays at 9:00 AM         |
| `0 0 1 * *`  | First day of every month    |
