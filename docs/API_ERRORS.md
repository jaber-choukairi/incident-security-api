# API Error Responses

## HTTP 404 - Not Found

Returned when an incident identifier does not exist.

Example:

{
  "detail": "Incident not found"
}

## HTTP 422 - Unprocessable Entity

Returned when the request body contains missing
or invalid fields.

Examples of invalid input:

- Empty incident title.
- Invalid severity.
- Invalid incident status.

## Monitoring

HTTP error responses are counted by the
http_request_errors_total metric.

Each response contains a request identifier
for log correlation.