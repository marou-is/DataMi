# Schema mapping report

**9 fields profiled** — 8 proposed · 1 corrected

**1 column(s) with no confident target match** — needs manual review, listed first.

| Source | → Target | Transformation | Confidence | Status | Reasoning |
|---|---|---|---|---|---|
| customers.id | *(no match)* | none | low | proposed | No matching target field for customer ID |
| customers.name | res_partner.name | none | high | proposed | Direct match between customer name and partner name |
| customers.status | res_partner.active | map "Active"/"active"/"ACTIVE" -> true, "Inactive" -> false | high | proposed | Status maps directly to active/inactive flag |
| customers.signup_date | res_partner.create_date | samples show 3 formats — "2023-01-15" (already ISO), "15/02/2023" (DD/MM/YYYY), "03-15-2023" (MM-DD-YYYY) — detect which pattern each value matches and convert to ISO 8601 | high | proposed | Signup date maps to creation date with format conversion needed |
| customers.email | res_partner.email | none | high | proposed | Direct match between customer email and partner email |
| orders.order_id | sale_order.name | none | high | proposed | Order ID maps directly to order name |
| orders.customer_id | sale_order.partner_id | none | high | proposed | Customer ID maps directly to partner ID |
| orders.order_date | sale_order.date_order | samples show 1 format — "2023-05-01" (already ISO) — no conversion needed | high | proposed | Order date maps directly to order date in ISO format |
| orders.amount | sale_order.amount_total | strip comma thousands separators (e.g. "1,250.00" -> 1250.00), then parse as decimal | high | corrected | Amount maps directly to total order amount with potential comma parsing needed |