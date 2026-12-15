# API Reference

Interactive OpenAPI docs are available at `GET /docs` when running the FastAPI server.

## `GET /health`
Returns service and PostgreSQL connectivity status (`200 OK`).

## `GET /version`
Returns current git `commit_sha`, `model_version`, and configured LLM model names.

## `POST /decide`
Evaluates an expense claim and bill against the reimbursement policy.
- **Request body**: `ClaimRequest` (`claim_id`, `bill_id`, `employee_id`, `grade`, `trip_purpose`, `travel_start_date`, `travel_end_date`, optional `prior_approval_id`, `bill_text` or `extracted_override`).
- **Response (`200 OK`)**: `DecisionResponse` (`decision`, `primary_rule_id`, `reason`, `evidence`, `retrieved_rule_ids`, `extracted`, `guardrail_notes`, `model_version`).
- **Errors**: `400` / `422` for invalid date ranges or malformed payloads (never `500` for bad input).

## `GET /claims/{claim_id}`
Returns the stored claim and latest decision from PostgreSQL (`404` if not found, `503` if database is unavailable).
