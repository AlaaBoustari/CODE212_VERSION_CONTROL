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

Sur `chantier-quatre` : committer les fichiers de mise en œuvre du chantier 4, s'assurer que Docker Desktop fonctionne, puis lancer :

```powershell
powershell -ExecutionPolicy Bypass -File ci/demo-chantier4.ps1 -CommitRevisions
```

Les preuves se trouvent sous `work/chantier-four/<date-heure>/` (ignoré par Git) : résultats Maven et provenance des deux builds, manifestes exacts, `promotion.diff`, `rollback.diff`, `revisions.txt`, preuve JSON des trois recettes (`01-stable`, `02-candidate`, `03-rollback`) et journal complet `demonstration.log`. La preuve compare la référence attendue au `RepoDigests`, la référence du conteneur lancé, son identifiant d'image et le résultat HTTP réellement observé. Le Docker local ne simule pas Argo CD ; il constitue la variante de recette locale autorisée par l'énoncé.

Pour arrêter les ressources dédiées après la démonstration : `docker stop code212-chantier4-recette code212-chantier4-registry`.

### États du suivi de soumissions

La migration Flyway V2 étend les états. Après autorisation de l'encadrant, `ci/projets autoriser-recette PROJET SHA BUILD DIGEST` fait passer `VERIFIED` à `DEPLOYING` uniquement pour le build et le digest déjà attestés. `ci/projets resultat-recette PROJET SHA BUILD DIGEST true|false` enregistre `READY` ou `DEPLOY_FAILED` après contrôle réel. Les commandes exigent les paramètres PostgreSQL du chantier 1. Les tests PostgreSQL vérifient le refus d'une autre image et l'impossibilité d'attribuer un résultat avant autorisation. Le retour en Git à une version déjà validée ne réécrit pas son résultat de build ni son digest historique.

### Product Label

La migration Flyway V3 crée la table `product_label`. `ci/projets attribuer-label PROJET SHA BUILD DIGEST VALIDATEUR` enregistre la décision du validateur avec le commit, le build et le digest. La commande refuse une version qui n'est pas `READY`, ainsi qu'un build ou un digest différent. Une répétition renvoie la première décision. `python ci/demo_chantier6.py livraison` demande le label pour V1, V2 et V3 : `product-label.txt` montre les états successifs et les réponses, `V2-product-label.json` contient la décision. Le validateur est simulé dans cette démonstration.

## Chantier 5 : bloquer une version dégradée

Mode exécuté : **simulation locale du déploiement progressif**, avec deux conteneurs Docker et sans cluster. Ni Argo Rollouts ni Prometheus ne sont utilisés. Les latences sont mesurées côté client par `ci/canary.py`.

La variable `DELAY_MS` ralentit `/materiels` et `/reservations` (0 par défaut). `/health` n'est pas ralenti : la version dégradée passe donc le contrôle de santé du chantier 4, et seule la mesure de latence la détecte.

| Règle | Valeur |
| --- | --- |
| Métrique | latence p95 des routes métier |
| Seuil | 300 ms, avec 1 % d'erreurs au maximum |
| Durée d'observation | 60 s |
| Minimum | 100 requêtes par version comparée |
| Part de trafic de la candidate | 20 % |

Le script envoie 10 requêtes par seconde : 2 à la candidate et 8 à la stable. Parmi ces 8, 2 servent de témoin et partent au même moment et sur la même route que celles de la candidate. La décision est `PROMOUVOIR`, `INTERROMPRE` ou `NON_CONCLUANT` si les données ne suffisent pas. Sans promotion, le conteneur candidat est arrêté, puis 20 requêtes vérifient que la stable répond encore.

Prérequis : Docker Desktop, Maven, Java 17+ et Python 3.9+. Après avoir committé les modifications :

```powershell
powershell -ExecutionPolicy Bypass -File ci/demo-chantier5.ps1
```

Le script lance `mvn clean verify`, publie l'image, vérifie sa provenance, puis mesure une candidate saine (`DELAY_MS=0`) et une candidate dégradée (`DELAY_MS=400`) avec la même image. Les preuves sont dans `work/chantier-five/<date-heure>/`. Celles du rapport sont conservées dans `mesures/chantier-five/` (JSON de décision et CSV de toutes les requêtes). Les latences varient d'une machine à l'autre.

Tests de la règle : `python -m unittest discover -s ci`. Nettoyage : `docker rm -f code212-chantier5-stable code212-chantier5-candidate code212-chantier5-registry`.

## Chantier 6 : mesurer le délai et la fréquence de livraison

Mode exécuté : **exécution locale**, sans Jenkins ni cluster. Les builds 1 à 3 sont des numéros locaux. Maven, PostgreSQL, le registre, les images et la recette Docker sont réels. L'autorisation de l'encadrant est automatique dans la démonstration.

| Indicateur | Définition |
| --- | --- |
| Délai commit-recette | instant `READY` moins instant `COMMIT`, pour les versions `READY` seulement |
| Fréquence | versions `READY` dans la période `[début, fin[`, divisées par sa durée en jours |

Refaire les calculs du rapport (Python 3.11+, sans dépendance) :

```sh
python ci/livraison.py indicateurs mesures/chantier-six/exemple-reconstitue.csv --debut 2026-12-15T00:00:00+01:00 --fin 2026-12-16T00:00:00+01:00
python ci/livraison.py indicateurs mesures/chantier-six/evenements.csv --debut 2026-12-30T00:00:00+01:00 --fin 2026-12-31T00:00:00+01:00
python ci/livraison.py comparer mesures/chantier-six/runs.csv
python -m unittest discover -s ci
```

Le script refuse un SHA, un build ou un digest qui change au sein d'une révision, ainsi qu'un `READY` sans build vert.

Produire de nouvelles mesures (Docker démarré, Maven, Java 17+) : `python ci/demo_chantier6.py livraison` (environ 6 min), puis `python ci/demo_chantier6.py comparaison` (environ 11 min). Le script travaille dans un clone sous `work/chantier-six/` et supprime ses conteneurs à la fin.

| Fichier de `mesures/chantier-six/` | Contenu |
| --- | --- |
| `exemple-reconstitue.csv` | Exemple fictif reconstitué d'après l'énoncé (V2 en 13 min), le CSV d'origine n'ayant pas été fourni |
| `evenements.csv`, `indicateurs.json` | Événements réels de V1, V2, V3 et résultat |
| `runs.csv`, `comparaison.json` | Durées des 11 builds et comparaison |
| `soumissions.csv` | État final de la table PostgreSQL de suivi |
| `V1-echec.txt`, `V2-provenance.json` | Cause de l'échec de V1, provenance de l'image livrée |
| `versions.bundle` | Commits de V1, V2, V3 : `git fetch mesures/chantier-six/versions.bundle demo/chantier-six` puis `git log FETCH_HEAD` |

Amélioration retenue : `JAVA_TOOL_OPTIONS='-XX:TieredStopAtLevel=1 -XX:+UseSerialGC'` dans le `Jenkinsfile`. L'option Maven `-o` a été écartée : hors ligne, CycloneDX est ignoré et le SBOM disparaît sans faire échouer le build. Le `Jenkinsfile` archive aussi `target/evenements.csv` (paramètre `VERSION` pour nommer la révision). La recette doit y ajouter `DEPLOIEMENT` puis `READY` ou `DEPLOY_FAILED`.
