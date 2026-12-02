# Schema mapping report

**9 fields profiled** — 9 proposed

**1 column(s) with no confident target match** — needs manual review, listed first.

| Source | → Target | Transformation | Confidence | Status | Reasoning |
|---|---|---|---|---|---|
| customers.id | *(no match)* | none | high | proposed | Internal source key, not a target field itself. |
| customers.name | res_partner.name | trim leading/trailing whitespace | high | proposed | Direct name match. |
| customers.signup_date | res_partner.create_date | parse mixed date formats (YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY) to ISO 8601 | high | proposed | Signup date maps to record creation date. |
| customers.email | res_partner.email | none | high | proposed | Direct match. |
| orders.customer_id | sale_order.partner_id | remap via customer id lookup table built during load | high | proposed | Foreign key to customer. |
| orders.amount | sale_order.amount_total | strip comma thousand separators, parse as decimal | high | proposed | Direct amount match. |
| orders.order_date | sale_order.date_order | parse ISO date to datetime | high | proposed | Direct date match. |
| customers.status | res_partner.active | map Active/active/ACTIVE -> true, Inactive -> false | medium | proposed | Closest semantic match; casing is inconsistent in source. |
| orders.order_id | sale_order.name | cast to string | medium | proposed | Order identifier maps to order reference. |