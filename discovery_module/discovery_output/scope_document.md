# Discovery scope document

**Tables/sheets found:** 2
**Total rows across all tables:** 11

## customers
- Rows: 6 · Columns: 5 · Duplicate rows: 1

| Column | Inferred type | Nulls | Unique | Sample values |
|---|---|---|---|---|
| id | numeric (id-like) | 0.0% | 5 (83.3%) | 1, 2, 3 |
| name | text | 0.0% | 5 (83.3%) | Youssef Amrani, Fatima Zahra,   Karim Idrissi  |
| status | text | 0.0% | 4 (66.7%) | Active, active, ACTIVE |
| signup_date | date | 0.0% | 5 (83.3%) | 2023-01-15, 15/02/2023, 2023-03-01 |
| email | text | 16.7% | 4 (66.7%) | youssef@example.com, fatima@example.com, karim@example.com |

## orders
- Rows: 5 · Columns: 4 · Duplicate rows: 0

| Column | Inferred type | Nulls | Unique | Sample values |
|---|---|---|---|---|
| order_id | numeric (id-like) | 0.0% | 5 (100.0%) | 101, 102, 103 |
| customer_id | numeric (id-like) | 0.0% | 5 (100.0%) | 1, 2, 3 |
| amount | numeric | 20.0% | 4 (80.0%) | 1,250.00, 980.50, 450 |
| order_date | date | 0.0% | 5 (100.0%) | 2023-05-01, 2023-05-02, 2023-05-03 |
