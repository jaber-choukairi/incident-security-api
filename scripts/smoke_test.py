"""End-to-end check of a running, disposable or local API."""
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8088").rstrip("/")


def request(method, path, payload=None, expected=200):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(base + path, data=body, method=method, headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        actual = response.status
        text = response.read().decode()
        assert actual == expected, (method, path, actual, text)
        assert response.headers.get("X-Request-ID"), "No trace ID"
    print(f"OK {method} {path} -> {actual}")
    return text


for _ in range(60):
    try:
        assert json.loads(request("GET", "/health"))["status"] == "ok"
        break
    except (URLError, OSError, AssertionError):
        time.sleep(2)
else:
    raise SystemExit("API not ready; inspect logs and port")

item = json.loads(request("POST", "/incidents", {
    "title": "Smoke test", "description": "Temporary test incident", "severity": "HIGH"
}, 201))
path = "/incidents/" + item["id"]
try:
    assert json.loads(request("GET", path))["id"] == item["id"]
    assert any(x["id"] == item["id"] for x in json.loads(request("GET", "/incidents")))
    assert json.loads(request("PATCH", path, {"status": "RESOLVED"}))["status"] == "RESOLVED"
    request("POST", "/incidents", {"title": "", "severity": "INVALID"}, 422)
    assert "http_request_duration_seconds_sum" in request("GET", "/metrics")
finally:
    request("DELETE", path, expected=204)
request("GET", path, expected=404)
print("All smoke checks passed.")
