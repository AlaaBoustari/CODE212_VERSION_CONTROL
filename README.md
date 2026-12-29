# Code 212 Projets

Le service de réservation du TP Jenkins sert de projet pilote. Il expose `/health`, `/materiels` et `/reservations`. Le suivi des soumissions se trouve dans le package `ma.uca.code212.projets`.

## Exécution

Java 17+, Maven et Docker démarré. Avec `mvn -B clean verify`, Testcontainers lance PostgreSQL 16, Surefire exécute les tests, Pact écrit le contrat dans `target/pacts/` et CycloneDX produit `target/bom.json`. Le SBOM décrit l'application Java et les bibliothèques livrées dans l'image.

Pour démarrer le service : `java -jar target/reservations-1.0.0.jar`. Vérification : `curl -fsS http://127.0.0.1:8080/health`.

## Jenkins

Créer un job **Pipeline script from SCM** avec le `Jenkinsfile` à la racine. L'agent doit avoir Java, Maven et Docker avec Buildx. Testcontainers doit pouvoir joindre le port publié par Docker. Le plugin JUnit publie les rapports Maven, y compris dans les runs rouges.

| Essai | Paramètres du job |
| --- | --- |
| Flyway rouge puis vert | `MIGRATION_INVALIDE=true`, puis `false` |
| Pact rouge puis vert | `PACT_SANS_COMMIT=true`, puis `false` |
| Image acceptée | `IMAGE_OCI=registre/équipe/reservations`, `IMAGE_CANDIDATE` vide |
| Image refusée | Même dépôt, `IMAGE_CANDIDATE` renseignée avec la référence par digest d'une autre image |

Configurer l'accès au registre sur l'agent. Pour les essais rouges, renseigner aussi `IMAGE_OCI` afin que la vue Jenkins montre la publication sautée après l'échec. Les deux paramètres de démonstration laissent la base des soumissions intacte.

`REVISION` permet de construire un SHA complet déjà récupéré par Git. Pour suivre une soumission dans PostgreSQL, renseigner `PROJET` et fournir `CODE212_DB_URL`, `CODE212_DB_USER` et `CODE212_DB_PASSWORD` dans l'environnement du job. Ce sont les paramètres de la base de suivi. Les tests utilisent leur propre base. Le premier résultat enregistré reste lié à son build. Pour répéter un exemple Jenkins sur le même commit avec un nouveau numéro de build, laisser `PROJET` vide ou utiliser un projet de démonstration distinct.

## Fichiers produits

- `target/resultat-build.json` contient `commit`, `buildNumber` et `passed`. Le même format est généré par le fournisseur HTTP de test Pact.
- `target/provenance.json` lie le commit, le build, le dépôt OCI et le digest renvoyé par le registre. C'est le manifeste archivé du job de confiance.
- `target/image-reference.txt` contient la référence `dépôt@sha256:…` vérifiée par le job. La commande de contrôle est `ci/projets verifier MANIFESTE SHA BUILD REFERENCE`.

La table `soumission` utilise la clé `(projet, commit_sha)`. Les commandes `ci/projets soumettre PROJET SHA` et `ci/projets resultat PROJET SHA RESULTAT_JSON` permettent aussi de reproduire l'enregistrement en local. En base, une version passe de `VERIFYING` à `TO_FIX` ou `VERIFIED`.

## Chantier 4 — Deployment GitOps et restauration

### Préparer une promotion dans Jenkins

Activer `PREPARER_RECETTE` et renseigner `IMAGE_OCI`. Le pipeline exécute toujours `mvn clean verify`, publie et vérifie la provenance du chantier 3, puis archive `target/reservations-recette.yaml`. La commande de génération contrôle le résultat vert, le SHA, le numéro de build et la référence exacte `depot@sha256:...` attestée :

```sh
ci/projets preparer-recette target/resultat-build.json target/provenance.json \
  SHA BUILD REFERENCE target/reservations-recette.yaml
```

Le manifeste contient un Deployment Kubernetes, un Service ClusterIP et des sondes readiness/liveness sur `/health`. Il ne modifie ni Git ni le cluster automatiquement. Après contrôle, l'encadrant intègre **le fichier généré** dans `gitops/recette/reservations.yaml`, avec un commit de configuration identifiant la promotion (ou une PR revue). Aucun tag flottant n'est utilisé.

### Recette avec cluster et Argo CD

Prérequis : Kubernetes, Argo CD et accès depuis le cluster au dépôt Git et au registre OCI du TP. Après le premier commit du manifeste, publier la branche de configuration sur le dépôt autorisé et appliquer `gitops/argocd/application.example.yaml` (adapter l'URL et la branche si un autre dépôt est utilisé). Pour un registre privé, configurer les identifiants dans le labo, jamais dans le dépôt.

```sh
kubectl apply -f gitops/argocd/application.example.yaml
argocd app get code212-recette
argocd app wait code212-recette --sync --health
kubectl -n code212-recette rollout status deployment/reservations
kubectl -n code212-recette get pods -l app=reservations -o wide
kubectl -n code212-recette get pods -l app=reservations -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.containers[0].image}{" "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
kubectl -n code212-recette port-forward service/reservations 18080:8080
```

Dans un autre terminal : `curl -fsS http://127.0.0.1:18080/health`. Relever la révision Git synchronisée, la référence d'image déclarée et l'`imageID` du runtime. Sur un index OCI multi-architecture, le runtime peut afficher le digest du manifeste de plateforme plutôt que celui de l'index ; le vérifier à partir des manifests du registre et de la plateforme du nœud. Pour restaurer : récupérer **le fichier de l'ancienne révision stable**, créer un nouveau commit Git et attendre la synchronisation/recette. Ne pas faire un `kubectl rollout undo` hors Git, car Argo CD réappliquera l'état déclaré.

### Variante sans cluster — démonstration réelle sur Docker Desktop (Windows)

Le script `ci/demo-chantier4.ps1` prépare, publie et valide deux images dans un registre local dédié, puis réalise trois recettes successives. La stable est construite à partir du commit de fin du chantier 3 (`c7d7478`), la candidate à partir du commit contenant le code du chantier 4. Les deux passent la suite Maven ; les numéros 1 et 2 sont ceux de la démonstration locale, pas des builds Jenkins. Le script produit trois commits **locaux** de configuration après validation de la provenance et n'effectue aucun push. Il remplace uniquement le conteneur de recette qu'il a créé et laisse la version stable active à la fin.

Sur `feature/chantier-four` : committer les fichiers de mise en œuvre du chantier 4, s'assurer que Docker Desktop fonctionne, puis lancer :

```powershell
powershell -ExecutionPolicy Bypass -File ci/demo-chantier4.ps1 -CommitRevisions
```

Les preuves se trouvent sous `work/chantier-four/<date-heure>/` (ignoré par Git) : résultats Maven et provenance des deux builds, manifestes exacts, `promotion.diff`, `rollback.diff`, `revisions.txt`, preuve JSON des trois recettes (`01-stable`, `02-candidate`, `03-rollback`) et journal complet `demonstration.log`. La preuve compare la référence attendue au `RepoDigests`, la référence du conteneur lancé, son identifiant d'image et le résultat HTTP réellement observé. Le Docker local ne simule pas Argo CD ; il constitue la variante de recette locale autorisée par l'énoncé.

Pour arrêter les ressources dédiées après la démonstration : `docker stop code212-chantier4-recette code212-chantier4-registry`.

### États du suivi de soumissions

La migration Flyway V2 étend les états. Après autorisation de l'encadrant, `ci/projets autoriser-recette PROJET SHA BUILD DIGEST` fait passer `VERIFIED` à `DEPLOYING` uniquement pour le build et le digest déjà attestés. `ci/projets resultat-recette PROJET SHA BUILD DIGEST true|false` enregistre `READY` ou `DEPLOY_FAILED` après contrôle réel. Les commandes exigent les paramètres PostgreSQL du chantier 1. Les tests PostgreSQL vérifient le refus d'une autre image et l'impossibilité d'attribuer un résultat avant autorisation. Le retour en Git à une version déjà validée ne réécrit pas son résultat de build ni son digest historique.
