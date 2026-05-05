# Data Quality Framework Guide

## Data Quality Dimensions

1. **Completeness**: Are all required fields populated?
2. **Accuracy**: Does the data reflect reality?
3. **Consistency**: Is data the same across systems?
4. **Timeliness**: Is data available when needed?
5. **Uniqueness**: Are there duplicates?
6. **Validity**: Does data conform to rules/formats?
7. **Integrity**: Are referential relationships maintained?

## Great Expectations Framework

The most widely used Python data quality library.

### Basic Usage
```python
import great_expectations as gx

context = gx.get_context()

# Create expectation suite
suite = context.add_expectation_suite(expectation_suite_name="orders.critical")

# Add expectations
validator = context.get_validator(
    batch_request=batch_request,
    expectation_suite_name="orders.critical"
)

# Core expectations
validator.expect_column_to_exist("order_id")
validator.expect_column_values_to_not_be_null("order_id")
validator.expect_column_values_to_be_unique("order_id")
validator.expect_column_values_to_be_of_type("amount", "float")
validator.expect_column_values_to_be_between("amount", min_value=0, max_value=1000000)
validator.expect_column_values_to_match_regex(
    "email", r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
)
validator.expect_column_values_to_be_in_set(
    "status", ["pending", "shipped", "delivered", "cancelled"]
)

# Statistical expectations
validator.expect_column_mean_to_be_between("amount", min_value=50, max_value=500)
validator.expect_table_row_count_to_be_between(min_value=1000, max_value=100000)
validator.expect_column_proportion_of_unique_values_to_be_between(
    "customer_id", min_value=0.8
)

validator.save_expectation_suite()
```

### Running Checkpoints
```python
# Create checkpoint
checkpoint = context.add_checkpoint(
    name="daily_orders_checkpoint",
    validations=[{
        "batch_request": {
            "datasource_name": "orders_datasource",
            "data_asset_name": "orders",
        },
        "expectation_suite_name": "orders.critical",
    }],
    action_list=[
        {
            "name": "store_validation_result",
            "action": {"class_name": "StoreValidationResultAction"},
        },
        {
            "name": "send_slack_notification",
            "action": {
                "class_name": "SlackNotificationAction",
                "slack_webhook": "${SLACK_WEBHOOK}",
                "notify_on": "failure",
            },
        },
    ],
)

results = checkpoint.run()
print(f"Validation passed: {results['success']}")
```

## dbt Tests for Data Quality

```yaml
# models/marts/_marts.yml
models:
  - name: fct_orders
    tests:
      - dbt_utils.recency:
          datepart: hour
          field: created_at
          interval: 2  # Data should be no older than 2 hours
    columns:
      - name: order_id
        tests:
          - unique
          - not_null
      - name: amount
        tests:
          - not_null
          - dbt_utils.expression_is_true:
              expression: ">= 0"
      - name: status
        tests:
          - accepted_values:
              values: ['pending', 'processing', 'shipped', 'delivered', 'cancelled']
      - name: customer_id
        tests:
          - not_null
          - relationships:
              to: ref('dim_customers')
              field: customer_id
```

### Custom dbt Tests
```sql
-- tests/no_future_orders.sql
-- Fail if any orders have a future date
SELECT order_id, order_date
FROM {{ ref('fct_orders') }}
WHERE order_date > CURRENT_DATE

-- tests/revenue_reconciliation.sql
-- Fail if daily revenue deviates >5% from yesterday
WITH today AS (
    SELECT SUM(amount) as total FROM {{ ref('fct_orders') }}
    WHERE order_date = CURRENT_DATE
),
yesterday AS (
    SELECT SUM(amount) as total FROM {{ ref('fct_orders') }}
    WHERE order_date = CURRENT_DATE - 1
)
SELECT 'Revenue anomaly detected' as error
FROM today, yesterday
WHERE ABS(today.total - yesterday.total) / NULLIF(yesterday.total, 0) > 0.05
```

## Data Quality Rules Engine

```python
from dataclasses import dataclass
from typing import Callable, List, Any
import pandas as pd

@dataclass
class QualityRule:
    name: str
    severity: str  # 'critical', 'warning', 'info'
    check: Callable[[pd.DataFrame], pd.Series]  # Returns boolean Series
    message: str

class DataQualityEngine:
    def __init__(self):
        self.rules: List[QualityRule] = []

    def add_rule(self, rule: QualityRule):
        self.rules.append(rule)
        return self

    def validate(self, df: pd.DataFrame) -> dict:
        results = {'passed': 0, 'failed': 0, 'warnings': [], 'errors': []}

        for rule in self.rules:
            failed_mask = ~rule.check(df)
            failed_count = failed_mask.sum()

            if failed_count > 0:
                message = f"{rule.name}: {failed_count} rows failed. {rule.message}"
                if rule.severity == 'critical':
                    results['errors'].append(message)
                    results['failed'] += failed_count
                else:
                    results['warnings'].append(message)
            else:
                results['passed'] += 1

        return results

# Usage
engine = DataQualityEngine()
engine.add_rule(QualityRule(
    name="no_null_order_id",
    severity="critical",
    check=lambda df: df['order_id'].notna(),
    message="Order ID must never be null"
))
engine.add_rule(QualityRule(
    name="positive_amount",
    severity="critical",
    check=lambda df: df['amount'] >= 0,
    message="Order amount must be non-negative"
))
engine.add_rule(QualityRule(
    name="valid_email",
    severity="warning",
    check=lambda df: df['email'].str.contains(r'@', na=False),
    message="Email format may be invalid"
))

results = engine.validate(df_orders)
```

## Anomaly Detection

```python
import numpy as np
from scipy import stats

def detect_anomalies_zscore(series: pd.Series, threshold: float = 3.0) -> pd.Series:
    """Flag values more than `threshold` standard deviations from mean."""
    z_scores = np.abs(stats.zscore(series.dropna()))
    return pd.Series(z_scores > threshold, index=series.dropna().index)

def detect_volume_anomaly(
    current_count: int,
    historical_avg: float,
    historical_std: float,
    threshold_sigma: float = 2.0
) -> bool:
    """Alert if record count deviates significantly from historical average."""
    z_score = abs(current_count - historical_avg) / max(historical_std, 1)
    return z_score > threshold_sigma

# Daily volume monitoring
def check_daily_volume(conn, table: str, date: str) -> dict:
    current = conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE dt = '{date}'"
    ).fetchone()[0]

    historical = conn.execute(f"""
        SELECT AVG(cnt), STDDEV(cnt)
        FROM (
            SELECT dt, COUNT(*) as cnt
            FROM {table}
            WHERE dt >= DATEADD(day, -30, '{date}') AND dt < '{date}'
            GROUP BY dt
        )
    """).fetchone()

    avg, std = historical
    is_anomaly = detect_volume_anomaly(current, avg, std or 0)

    return {
        'table': table,
        'date': date,
        'current_count': current,
        'historical_avg': round(avg, 0),
        'is_anomaly': is_anomaly,
    }
```

## SLA Monitoring

```python
from datetime import datetime, timedelta

def check_data_freshness(conn, table: str, max_delay_hours: int = 2) -> bool:
    """Check if data is fresh enough (within SLA)."""
    result = conn.execute(
        f"SELECT MAX(loaded_at) FROM {table}"
    ).fetchone()[0]

    if result is None:
        return False

    delay = datetime.utcnow() - result
    return delay < timedelta(hours=max_delay_hours)

# Data quality scorecard
def generate_quality_scorecard(checks: list[dict]) -> dict:
    passed = sum(1 for c in checks if c['passed'])
    total = len(checks)
    score = (passed / total) * 100 if total > 0 else 0

    critical_failures = [c for c in checks if not c['passed'] and c['severity'] == 'critical']

    return {
        'score': round(score, 1),
        'passed': passed,
        'failed': total - passed,
        'critical_failures': len(critical_failures),
        'status': 'PASS' if not critical_failures else 'FAIL',
    }
```
