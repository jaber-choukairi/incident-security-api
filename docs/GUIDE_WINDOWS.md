# Guide pratique — Windows PowerShell

## 0. Avant de commencer
Décompresse le ZIP sur le Bureau dans son propre dossier incident-security-api. Ouvre ce dossier dans VS Code. Ne copie pas les fichiers dans devsecops-platform. Vérifie les outils :

```powershell
py -0p
git --version
docker version
docker compose version
minikube version
kubectl version --client
```

Docker Desktop doit être démarré. Les commandes suivantes sont à lancer depuis le nouveau dossier racine (celui qui contient app.py).

## 1. Backend et tests

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
(Get-Content app.py).Count
```

Attendu : 11 tests OK et 148 lignes. Si tu utilises Python 3.10, remplace seulement py -3.12 par py -3.10. Pas besoin d'activer le venv dans PowerShell.

Terminal 1 :

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8088 --no-access-log
```

Terminal 2 :

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test.py
```

Ouvre /docs, teste POST /incidents, copie l'ID, puis teste GET, PATCH, DELETE. Il est normal que GET /incidents retourne [] au départ. Importe le fichier Postman de docs si tu préfères Postman. Exécute les requêtes dans l'ordre de la collection.

## 2. Conteneurisation

Ferme Uvicorn avec Ctrl+C. Exécute :

```powershell
docker compose up -d --build
docker compose ps
.\.venv\Scripts\python.exe scripts/smoke_test.py
```

L'API utilise l'image incident-api:dev, port local 8088. La base SQLite est dans un volume nommé. Les services Prometheus/Grafana utilisent 9091/3001 pour ne pas gêner l'ancien projet. Si une instance de Grafana a déjà initialisé son volume, modifier .env ne change pas automatiquement le mot de passe enregistré.
Pour voir les logs : docker compose logs -f api. Ctrl+C arrête seulement l'affichage des logs, pas les conteneurs.

## 3. Observabilité

1. http://localhost:9091/targets : incident-api = UP.
2. http://localhost:9091/graph : exécute les requêtes PromQL suivantes :
   - http_requests_total
   - http_request_errors_total
   - rate(http_requests_total[1m])
   - 1000 * rate(http_request_duration_seconds_sum[1m]) / clamp_min(rate(http_request_duration_seconds_count[1m]), 0.000001)
3. http://localhost:3001 : admin et le mot de passe de .env (par défaut local-demo-only). Dashboards → DevOps → Security Incident API — Observability.
4. Génére du trafic :

```powershell
1..30 | ForEach-Object { Invoke-RestMethod http://localhost:8088/health | Out-Null; Start-Sleep -Milliseconds 500 }
```

5. Démonstration trace (le header traceparent envoyé porte un identifiant de démonstration, l'API crée un nouveau span) :

```powershell
$r = Invoke-WebRequest -UseBasicParsing -Uri http://localhost:8088/health -Headers @{traceparent="00-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-bbbbbbbbbbbbbbbb-01"}
$r.Headers["X-Request-ID"]
$r.Headers["traceparent"]
docker compose logs api | Select-String "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
```

Le même trace_id doit apparaître dans les événements JSON de début/fin avec un span_id et duration_ms. Ce n'est pas Jaeger/Tempo, mais un traçage élémentaire de requête.

## 4. Sécurité

Les scans suivants doivent être effectués uniquement sur cette API de test qui t'appartient. N'utilise pas une base d'incidents réels avec DAST.

### Bandit (SAST)

```powershell
New-Item -ItemType Directory -Force reports | Out-Null
.\.venv\Scripts\python.exe -m bandit -r app.py -ll -ii -f json -o reports/bandit.json
$LASTEXITCODE
```

Le code 0 indique que le scan n'a pas trouvé de résultat bloquant selon les seuils choisis. Un résultat réel doit être analysé, pas ignoré pour rendre le pipeline vert.

### Trivy (scanner l'image)

Si Trivy est déjà installé :

```powershell
trivy image --severity HIGH,CRITICAL --format json --output reports/trivy.json incident-api:dev
.\.venv\Scripts\python.exe security/check_trivy.py reports/trivy.json
```

Sinon, méthode avec Docker (peut prendre quelques minutes et beaucoup d'espace) :

```powershell
docker save -o reports/incident-image.tar incident-api:dev
docker run --rm --mount "type=bind,source=$((Resolve-Path reports).Path),target=/reports" aquasec/trivy:0.77.0 image --input /reports/incident-image.tar --severity HIGH,CRITICAL --format json --output /reports/trivy.json
.\.venv\Scripts\python.exe security/check_trivy.py reports/trivy.json
```

HIGH : à analyser. CRITICAL : échec du contrôle. Mettre à jour les dépendances ou l'image de base puis reconstruire et rescanner. L'archive TAR locale peut être supprimée après scan.

### OWASP ZAP (DAST) — instance jetable

Les commandes créent un réseau distinct et un nouveau conteneur avec une base vide, non exposé sur le PC. Le scan actif peut modifier les données et ne doit pas viser un service réel.

```powershell
New-Item -ItemType Directory -Force reports/zap | Out-Null
docker network create incident-zap-net
docker run -d --name incident-zap-api --network incident-zap-net incident-api:dev
docker exec incident-zap-api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read())"
```

Si le dernier test échoue, attends quelques secondes puis réessaie. Lance ensuite :
```powershell
docker run --rm --network incident-zap-net --mount "type=bind,source=$((Resolve-Path reports/zap).Path),target=/zap/wrk" ghcr.io/zaproxy/zaproxy:stable zap-api-scan.py -t http://incident-zap-api:8000/openapi.json -f openapi -I -J zap.json -r zap.html -T 10
$zapExit = $LASTEXITCODE
$zapExit
```

Si le scan a terminé avec le code 0, vérifie le rapport (le flag -I ne fait pas échouer ZAP sur les WARN ; notre contrôle JSON bloque toute alerte High) :

```powershell
.\.venv\Scripts\python.exe security/check_zap.py reports/zap/zap.json
Start-Process reports/zap/zap.html
```

Un code non nul ou un rapport manquant doit être investigué. Nettoyage :

```powershell
docker rm -f incident-zap-api
docker network rm incident-zap-net
```

## 5. Kubernetes local

Ferme Compose : docker compose down. Suis les commandes Minikube du README. Garde le terminal port-forward ouvert, lance le test smoke dans un autre terminal.
Si le port est réservé utilise 8089:8000, puis lance scripts/smoke_test.py avec http://127.0.0.1:8089.
Si le PVC est Pending, vérifie :

```powershell
kubectl --context incident-academic get storageclass
kubectl --context incident-academic describe pvc incident-data -n incident-academic
kubectl --context incident-academic get events -n incident-academic --sort-by=.lastTimestamp
```

Si le pod n'est pas Ready : describe pod, logs, vérifie que l'image est chargée. Les ressources sont modestes mais si ton autre Minikube tourne, tu peux le stopper sans supprimer ses données pour libérer la RAM.
Pour un redémarrage après modifications : rebuild Docker, reload Minikube image, kubectl rollout restart deployment/incident-api, puis rollout status. Si l'image en cache persiste, utilise un nouveau tag et kubectl set image.
Arrêt après TP : Ctrl+C pour port-forward, puis minikube stop -p incident-academic. Ne lance pas minikube delete sauf si tu acceptes de supprimer ce cluster et ses données.

## 6. Après extinction du PC
Docker Desktop d'abord. Si tu veux Compose, docker compose up -d. Si tu veux Kubernetes, minikube start -p incident-academic puis port-forward (voir README). Évite de faire les deux sur le même port 8088.

## 7. GitHub Actions
Voir GITHUB_WORKFLOW.md. Dans l'onglet Actions, ouvre le run, lis les étapes et récupère devsecops-evidence. Le pipeline ne doit passer au vert que si les étapes requises réussissent. Le package GHCR apparaît après publication sur main. Tu peux changer sa visibilité selon les règles de l'école. Ne rends pas le code public si ton enseignant l'interdit.

## 8. Captures d'écran à collecter (réelles)
- Tests unitaires + smoke
- Swagger : POST et GET d'un incident
- docker compose ps et docker image ls
- Prometheus targets UP + Grafana avec du trafic
- Logs JSON corrélés avec trace_id
- Rapports Bandit, Trivy, ZAP et contrôles
- kubectl get pods,svc,pvc + accès à Swagger via Kubernetes
- Actions, package publié, issues, véritables PRs et revues d'un camarade
