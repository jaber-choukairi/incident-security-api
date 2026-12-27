# Workflow GitHub académique — à réaliser avec des changements réels

Le ZIP fournit un starter fonctionnel. Demande à l'enseignant s'il accepte une base préparée avec assistance IA ou inspirée d'un ancien projet. Ne prétends pas que les éléments préexistants ont été écrits pendant une autre période. Ne modifie pas les dates Git et n'invente pas de revue.

## 1. Nouveau dépôt
Créer un dépôt GitHub vide nommé incident-security-api (privé ou public selon consignes de l'école). Dans le dossier extrait :

```powershell
git init
git branch -M main
git add .
git status
git commit -m "chore: import functional academic starter"
git remote add origin https://github.com/TON_USERNAME/incident-security-api.git
git push -u origin main
```

Configurer les permissions/actions si l'organisation les restreint. Aucun token Docker Hub n'est requis : le workflow publie dans GHCR avec GITHUB_TOKEN. Un push main peut publier une image si tous les contrôles réussissent. Les rapports sont produits à chaque exécution.

## 2. Organiser le travail
Créer un GitHub Project facultatif et les Issues correspondant à de vrais travaux encore ouverts, par exemple :
- Ajouter un filtre de sévérité et tests (attention à la contrainte <150 lignes; refactoriser si nécessaire).
- Améliorer la documentation des erreurs HTTP.
- Valider les métriques avec des cas d'erreur supplémentaires.
- Durcir un finding réel remonté par les scans.
- Vérifier la persistance du PVC après redémarrage.
- Collecter les preuves et rédiger le rapport.

Ne ferme une Issue que lorsque le résultat est vérifié. Le projet est individuel : le camarade joue le rôle de reviewer, pas d'auteur fictif.

## 3. Branche, commit, PR pour chaque tâche réelle
Exemple Issue #1 (adapter au vrai numéro) :

```powershell
git switch -c feat/severity-filter
# Implémenter réellement la tâche et lancer les tests.
git add app.py tests
git commit -m "feat: add incident severity filter"
git push -u origin feat/severity-filter
```

Sur GitHub, créer la Pull Request vers main et ajouter Closes #1. Demander une review réelle à un camarade, discuter de ses retours, corriger, vérifier les Actions et merger lorsque c'est prêt. Faire aussi une revue constructive sur son projet, avec des exemples précis (test manquant, validation d'entrée, erreurs, observabilité). Ne pas simuler de revue. Puis git switch main et git pull.

## 4. Preuves de publication
Actions → run réussi → Artifacts → devsecops-evidence. Sur le dépôt, Packages → image GHCR. Une fois le paquet public si autorisé :
```powershell
docker pull ghcr.io/ton_username/incident-security-api:latest
```

Si privé, utiliser l'authentification GHCR prévue par GitHub. Jamais de token dans le code ou le README. Le déploiement CI est dans Kind éphémère ; la démonstration locale est dans ton Minikube. Une infrastructure cloud est un bonus, non incluse.
