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
