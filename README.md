# Code 212 Projets

Le service de réservation du TP Jenkins sert de projet pilote. Le projet utilise Java 17 et Maven.

Construire avec `mvn -B clean verify`, puis lancer `java -jar target/reservations-1.0.0.jar`.

Les soumissions sont enregistrées en PostgreSQL et identifiées par le projet et le SHA.
Avec Docker démarré, Maven lance une base de test. Le paramètre Jenkins
`MIGRATION_INVALIDE` permet de vérifier le blocage en cas d'erreur de migration.
