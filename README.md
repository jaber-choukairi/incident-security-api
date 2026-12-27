# Security Incident API — DevOps academic project

Small REST API for managing security incidents, with an end-to-end DevOps pipeline. Designed for the academic brief **DevOps Project** (backend under 150 lines). This is a new standalone implementation inspired by an earlier personal DevSecOps platform, not a copy of its repository. Reuse or AI-assisted code should be declared according to the instructor's rules.

## Stack and architecture

- Python 3.12 (3.10+ supported by the selected runtime dependencies), FastAPI, SQLite
- GitHub Actions, GitHub Container Registry (GHCR)
- Docker, Docker Compose, Kubernetes (Minikube locally, Kind in CI)
- Prometheus, Grafana, JSON logs and lightweight W3C trace context
- Bandit (SAST), Trivy (container vulnerabilities), OWASP ZAP (DAST)

```mermaid
flowchart LR
    Client[Postman / Swagger] --> API[FastAPI]
    API --> DB[(SQLite)]
    API --> Logs[JSON logs with trace_id]
    API -->|/metrics| Prom[Prometheus]
    Prom --> Graf[Grafana]
    Git[Push / Pull request] --> Test[Tests + Bandit]
    Test --> Docker[Docker build + Trivy]
    Docker --> Zap[Disposable API + ZAP]
    Zap --> K8s[Kind deployment + smoke test]
    K8s --> Registry[GHCR on main]
```

## 1. Local development

In Windows PowerShell, from the extracted repository (not the old PFE folder):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8088 --no-access-log
```

If Python 3.12 is unavailable, use `py -3.10 -m venv .venv` instead (the package metadata permits Python 3.10; automated verification here used 3.12). On Linux/macOS use `python3 -m venv .venv` and `.venv/bin/python` instead. Run the remaining Python commands using your virtual environment.

Open http://localhost:8088/docs (Swagger), http://localhost:8088/health and http://localhost:8088/metrics.

A separate terminal can run an end-to-end smoke test against the started server:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test.py
```

The test creates one temporary incident, verifies it and deletes it. Stop the local server with Ctrl+C before Docker or Kubernetes port-forward using port 8088.

## 2. API

| Method | Route | Expected |
|---|---|---|
| GET | /health | 200, status ok |
| GET | /incidents | 200, list |
| POST | /incidents | 201, new incident |
| GET | /incidents/{id} | 200 or 404 |
| PATCH | /incidents/{id} | 200 or 404; update status |
| DELETE | /incidents/{id} | 204 or 404 |
| GET | /metrics | 200, Prometheus metrics |

Create an incident from Swagger/Postman with the following JSON:

```json
{"title":"Vulnerable image","description":"Review the dependency update","severity":"HIGH"}
```

Severity: LOW, MEDIUM, HIGH, CRITICAL. Status: OPEN, IN_PROGRESS, RESOLVED.

PowerShell example:

```powershell
$body = @{title="Vulnerable image";description="Review dependency";severity="HIGH"} | ConvertTo-Json
$incident = Invoke-RestMethod -Method Post -Uri http://localhost:8088/incidents -ContentType application/json -Body $body
$incident
Invoke-RestMethod -Method Get -Uri "http://localhost:8088/incidents/$($incident.id)"
Invoke-RestMethod -Method Patch -Uri "http://localhost:8088/incidents/$($incident.id)" -ContentType application/json -Body '{"status":"RESOLVED"}'
```

Import `docs/incident-api.postman_collection.json` to run the API sequence; change its baseUrl if necessary. Invalid fields return 422.

## 3. Docker + monitoring

Start Docker Desktop (Linux containers). Stop the local API if running.

```powershell
Copy-Item .env.example .env
# Edit .env to choose your own Grafana demo password.
docker compose up -d --build
docker compose ps
.\.venv\Scripts\python.exe scripts/smoke_test.py
docker compose logs -f api
```

- API: http://localhost:8088/docs
- Prometheus: http://localhost:9091/targets (job incident-api should be UP)
- Grafana: http://localhost:3001 (admin / password chosen in .env). Dashboard **DevOps / Security Incident API — Observability** is provisioned. Give Prometheus 30–60 seconds and generate requests.
- Stop: `docker compose down` (named volumes retained).

See [docs/GUIDE_WINDOWS.md](docs/GUIDE_WINDOWS.md) for workload generation, trace visualization and exact scan procedures.

## 4. Kubernetes

Stop Compose first if it is using port 8088. The dedicated Minikube profile prevents interference with your old PFE cluster.

```powershell
docker build -t incident-api:dev .
minikube start -p incident-academic --driver=docker
minikube -p incident-academic image load incident-api:dev
kubectl --context incident-academic apply -f k8s/namespace.yaml
kubectl --context incident-academic apply -f k8s/pvc.yaml -f k8s/deployment.yaml -f k8s/service.yaml
kubectl --context incident-academic rollout status deployment/incident-api -n incident-academic --timeout=180s
kubectl --context incident-academic get pods,svc,pvc -n incident-academic
kubectl --context incident-academic port-forward -n incident-academic svc/incident-api 8088:8000
```

Keep port-forward running and test Swagger or run the smoke script in a second terminal. For logs: `kubectl --context incident-academic logs -n incident-academic deployment/incident-api`. For a later restart: `minikube start -p incident-academic` then port-forward. An existing image tagged dev must be reloaded and the deployment restarted after source changes. The PVC needs the cluster's default StorageClass. Use a single replica because SQLite uses a single local volume.

## 5. GitHub workflow

The pipeline runs on push to main and PRs targeting main. It enforces the backend length, runs tests, Bandit, Docker build, Trivy, a disposable running API + OWASP ZAP, and deployment/smoke tests in Kind. It uploads actual reports as Actions artifacts and publishes the tested image to GHCR on main only using the built-in GITHUB_TOKEN. Image: `ghcr.io/<github-owner>/<repo>:latest` or the exact commit SHA. Set package visibility if you want unauthenticated pulls. The Kind cluster exists only during CI, not as a long-running hosted deployment.

Use real Issues, branches, PRs and peer reviews for your own changes; see [docs/GITHUB_WORKFLOW.md](docs/GITHUB_WORKFLOW.md). The archive has no Git history, fake commit dates, issues, colleague reviews or manufactured scan reports.

## 6. Observability and security decisions

- Prometheus exposes global per-process totals and duration summary count/sum (including health/scrape requests); Grafana calculates throughput and mean latency.
- Logs record request start/end, method, route template, status, duration and trace/span IDs. Incoming valid traceparent identifiers are propagated; no payload or credentials are logged. This is basic correlation, not a full OpenTelemetry trace exporter.
- SQLite parameters and validated inputs, non-root container, dropped capabilities and security headers. Bandit gates medium/high findings at medium/high confidence. Trivy collects HIGH + CRITICAL and blocks on CRITICAL, including unfixed findings. ZAP active scan runs only against disposable test data; its JSON gate blocks high-risk alerts and retains other alerts for review.
- The API has no login or authorization and uses local HTTP. Do not expose it to the Internet or real sensitive incident data. Authentication, TLS, backups, external tracing and multi-replica storage are production improvements, outside this small academic scope.
- Compose data and Kubernetes PVC are independent. Do not expect the same incidents in both.

## 7. Project submission

Use the guide for evidence and the 1–2 page report / presentation templates in docs. Fill them after your own tests. The backend and local HTTP smoke test were executed during preparation; Docker, Minikube, registry publication and the actual SAST/DAST scans must be validated in your environment or GitHub Actions.

Official references: [GitHub container publishing](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images), [ZAP API scan](https://www.zaproxy.org/docs/docker/api-scan/), [Trivy Action](https://github.com/aquasecurity/trivy-action), [Kind Action](https://github.com/helm/kind-action), [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/).
