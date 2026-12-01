# Scholarship Rule DSL Reference

Rules are stored as versioned JSON in `rule_sets.rules_json` and evaluated by `ScholarshipRulesEngine`.

## Supported Rule Types

- `max_value`: `{ "name": "income_ceiling", "type": "max_value", "field": "annual_income", "threshold": 250000, "weight": 1.0 }`
- `min_value`: `{ "name": "min_percentage", "type": "min_value", "field": "percentage_cgpa", "threshold": 40, "weight": 1.0 }`
- `range`: `{ "name": "age_range", "type": "range", "field": "age", "min": 16, "max": 35, "weight": 0.8 }`
- `in_list`: `{ "name": "category", "type": "in_list", "field": "category", "values": ["SC", "ST"], "weight": 1.0 }`
- `required_documents`: `{ "name": "required_docs", "type": "required_documents", "documents": ["MARKSHEET", "INCOME_CERTIFICATE", "AADHAAR"] }`
- `document_validity`: `{ "name": "income_cert_validity", "type": "document_validity", "document_type": "INCOME_CERTIFICATE", "max_age_months": 12 }`
- `not_empty`, `regex_match`
- `group`: `{ "name": "composite", "type": "group", "operator": "AND" | "OR" | "NOT", "rules": [...] }`

## Outcomes
- `LIKELY_ELIGIBLE`
- `LIKELY_INELIGIBLE`
- `NEEDS_REVIEW` (when ≥ 30% of rules evaluate to `UNKNOWN` or data is missing)
