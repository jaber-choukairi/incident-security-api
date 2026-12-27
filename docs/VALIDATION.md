# Validation de préparation (réelle)

- Python 3.12.16, FastAPI 0.141.1, Uvicorn 0.52.1, HTTPX 0.28.1 : disponibles dans l'environnement de préparation.
- app.py : 148 lignes.
- 11 tests unittest : **OK** (CRUD, validation, erreurs, persistance, métriques, traçage, entrée SQL traitée comme donnée).
- Smoke test sur un vrai serveur Uvicorn local : **OK**, neuf vérifications HTTP (health, create, read, list, patch, validation, metrics, delete, not found).
- Syntaxe Python, JSON, YAML et cohérence de base des sélecteurs/ports/images : vérifiées.
- Contrôles JSON Trivy/ZAP : testés avec six fixtures synthétiques (acceptation, blocage et rapport invalide). Ce ne sont PAS des rapports de sécurité réels.

Non exécutés dans l'environnement de préparation : build Docker, Docker Compose, dashboard Grafana en direct, Bandit, Trivy et ZAP réels, Minikube/Kind, workflow GitHub, publication GHCR. Les manifests et procédures sont fournis ; il faut exécuter et vérifier ces outils sur ton PC ou GitHub Actions.

Le ZIP n'inclut aucune donnée réelle, token, image Docker, dépôt Git, preuve GitHub ou fausse capture.
