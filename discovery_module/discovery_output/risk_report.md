# Risk report

**3 high · 5 medium · 0 low** severity findings

| Severity | Table | Issue | Recommendation |
|---|---|---|---|
| high | customers | 1 fully duplicate rows | Deduplicate before extraction, or confirm duplicates are intentional. |
| high | customers | 'id' looks like an identifier but has 1 duplicate values | Confirm the intended primary key before mapping; target systems will likely reject duplicate keys. |
| high | orders | 'customer_id' references 1 values (20.0%) not found in customers.id | Likely orphaned foreign keys — resolve or flag for exclusion before load to protect referential integrity. |
| medium | customers | 'name': contains leading/trailing whitespace | Normalize during the transformation stage before loading. |
| medium | customers | 'signup_date': mixed date formats detected: DD-MM-YYYY, MM/DD/YYYY or DD/MM/YYYY, YYYY-MM-DD | Normalize during the transformation stage before loading. |
| medium | customers | 'email' is 16.7% empty | Confirm whether this field is required downstream; plan a default or exclusion rule. |
| medium | orders | 'amount' is 20.0% empty | Confirm whether this field is required downstream; plan a default or exclusion rule. |
| medium | orders | 'amount': numeric values mix comma-separated and plain formats | Normalize during the transformation stage before loading. |