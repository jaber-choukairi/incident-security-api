import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app

PAYLOAD = {"title": "Image vulnérable", "description": "Upgrade dependency", "severity": "HIGH"}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {"INCIDENT_DB_PATH": os.path.join(self.temp.name, "test.db")})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def create(self):
        result = self.client.post("/incidents", json=PAYLOAD)
        self.assertEqual(result.status_code, 201)
        return result.json()

    def test_health(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_empty(self):
        self.assertEqual(self.client.get("/incidents").json(), [])

    def test_crud(self):
        item = self.create()
        self.assertEqual(item["status"], "OPEN")
        path = "/incidents/" + item["id"]
        self.assertEqual(self.client.get(path).json(), item)
        self.assertEqual(self.client.get("/incidents").json(), [item])
        self.assertEqual(self.client.patch(path, json={"status": "RESOLVED"}).json()["status"], "RESOLVED")
        deleted = self.client.delete(path)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_invalid_fields(self):
        for body in ({**PAYLOAD, "severity": "bad"}, {**PAYLOAD, "title": " "},
                     {**PAYLOAD, "title": "x" * 121}, {**PAYLOAD, "unexpected": 1}):
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/incidents", json=body).status_code, 422)

    def test_missing(self):
        self.assertEqual(self.client.get("/incidents/missing").status_code, 404)
        self.assertEqual(self.client.patch("/incidents/missing", json={"status": "OPEN"}).status_code, 404)
        self.assertEqual(self.client.delete("/incidents/missing").status_code, 404)

    def test_invalid_status(self):
        self.assertEqual(self.client.patch("/incidents/" + self.create()["id"],
                                           json={"status": "INVALID"}).status_code, 422)

    def test_trace_and_headers(self):
        trace = "a" * 32
        response = self.client.get("/health", headers={"traceparent": "00-" + trace + "-" + "b" * 16 + "-01"})
        self.assertEqual(response.headers["x-request-id"], trace)
        self.assertRegex(response.headers["traceparent"], r"^00-a{32}-[0-9a-f]{16}-01$")
        self.assertNotEqual(response.headers["traceparent"].split("-")[2], "b" * 16)
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_bad_trace(self):
        response = self.client.get("/health", headers={"traceparent": "bad"})
        self.assertRegex(response.headers["x-request-id"], r"^[a-f0-9]{32}$")

    def test_metrics(self):
        def counter(name):
            lines = self.client.get("/metrics").text.splitlines()
            return float(next(line.split()[1] for line in lines if line.startswith(name + " ")))
        before = counter("http_requests_total")
        self.client.get("/health")
        self.assertGreater(counter("http_requests_total"), before)
        errors = counter("http_request_errors_total")
        self.client.get("/incidents/missing")
        self.assertGreater(counter("http_request_errors_total"), errors)
        self.assertGreater(counter("http_request_duration_seconds_sum"), 0)

    def test_sql_input_is_data(self):
        body = {**PAYLOAD, "title": "test'; DROP TABLE incidents;--"}
        result = self.client.post("/incidents", json=body)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(self.client.get("/incidents").json()[0]["title"], body["title"])

    def test_persistence(self):
        item = self.create()
        with TestClient(app) as second_client:
            self.assertEqual(second_client.get("/incidents/" + item["id"]).json(), item)

    def test_zero_trace_id_is_replaced(self):
        response = self.client.get(
            "/health",
            headers={
                "traceparent":
                    "00-"
                    + "0" * 32
                    + "-"
                    + "b" * 16
                    + "-01"
            }
        )

        trace_id = response.headers["x-request-id"]

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(trace_id, "0" * 32)
        self.assertRegex(trace_id, r"^[a-f0-9]{32}$")


if __name__ == "__main__":
    unittest.main()
