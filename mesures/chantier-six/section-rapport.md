# Chantier 06 : mesurer le délai et la fréquence de livraison

**Mode réellement exécuté :** exécution locale sous Windows 10 avec Docker Desktop, le 30/12/2026. Maven, PostgreSQL 16, le registre OCI, les images et les conteneurs de recette sont réels. Jenkins et Argo CD n'ont pas été utilisés : les numéros de build 1 à 3 sont locaux. L'autorisation de l'encadrant est simulée par le script.

## Modification effectuée

- `ci/livraison.py` calcule le délai, la fréquence et la comparaison avant/après. `ci/test_livraison.py` contient ses tests.
- `ci/demo_chantier6.py` livre V1, V2 et V3 et exporte leurs événements horodatés. Le commit, le build et le digest sont rattachés à la même révision.
- Le `Jenkinsfile` exporte les événements du build et applique le réglage JVM mesuré ci-dessous.

## Vérification du calcul

Le CSV annoncé par l'énoncé n'a pas été fourni. Nous l'avons reconstitué avec des données fictives respectant les deux résultats donnés.

**Résultat attendu :** V2 prend 13 minutes et V1 est exclue.
**Preuve observée :** V2 = 13 min 00 s, V1 = `TO_FIX`, non comptée.

> Capture 6.1 : chantier 06, CSV d'exemple, commande `livraison.py indicateurs`. Prouve que le calcul retrouve la valeur de l'énoncé.

## Délai et fréquence sur nos versions

**Résultat attendu :** seule V2, qui atteint `READY`, entre dans la mesure.

| Version | Commit | Build local | Statut | Délai commit-recette | Cause |
| --- | --- | --- | --- | --- | --- |
| V1 | `ccbda71` | 1 | TO_FIX | non compté | Migration Flyway V3 : colonne `statu` inexistante |
| V2 | `5dd08b5` | 2 | READY | **1 min 32 s** | Migration corrigée, `/health` répond |
| V3 | `3d842dc` | 3 | DEPLOY_FAILED | non compté | Tests verts, mais service inaccessible hors du conteneur |

Digest de V2 : `sha256:2e954abec4d7153d1f08b2ca7b6a6c1c89f7e2bc154cdfa4ec29f2871054b802`

**Fréquence :** 1 livraison sur la période du 30/12/2026 00:00 au 31/12/2026 00:00 (UTC+1), soit 1 par jour.

> Capture 6.2 : chantier 06, commits `ccbda71`, `5dd08b5` et `3d842dc`, builds locaux 1 à 3. Prouve que seule la version livrée est comptée et que chaque étape porte le même SHA.

**Interprétation :** 1 min 32 s est le délai d'une chaîne automatique, avec un commit créé juste avant le build. Il n'inclut ni revue humaine ni attente d'autorisation. Une seule livraison ne permet pas d'estimer un rythme habituel. V3 montre qu'un build vert ne suffit pas : c'est la recette qui a détecté le défaut, et V2 est restée accessible.

## Comparaison avant et après amélioration

**Amélioration :** `JAVA_TOOL_OPTIONS='-XX:TieredStopAtLevel=1 -XX:+UseSerialGC'`. Les JVM du pipeline vivent peu de temps, une compilation JIT plus légère leur convient mieux.

**Protocole :** `mvn -B clean verify` sur le commit `d18e7ac`, 5 runs par variante, ordre alterné, un run de chauffe exclu. Caches chauds dans les deux cas : dépôt Maven rempli (0 téléchargement) et images Docker présentes.

| Variante | Runs | Médiane | Min | Max |
| --- | --- | --- | --- | --- |
| Avant | 5 | 63,7 s | 61,7 s | 78,9 s |
| Après | 5 | 50,4 s | 44,1 s | 53,6 s |

**Preuve observée :** la médiane baisse de 13,3 s (20,9 %). Le run « après » le plus lent est plus rapide que le run « avant » le plus rapide. Les 25 tests passent et le SBOM est produit dans tous les runs.

> Capture 6.3 : chantier 06, commit `d18e7ac`, 10 builds locaux comparés. Prouve le gain et montre que les contrôles sont identiques.

**Interprétation :** sur cette machine et avec des caches chauds, le gain est net. Les données ne permettent pas de prévoir le gain sur l'agent Jenkins du labo ni avec un cache vide. Le délai de V2 a été mesuré avec l'amélioration déjà active : il ne sert pas à la comparaison.

**Piste écartée :** le mode hors ligne de Maven (`-o`) accélère aussi le build, mais il saute la production du SBOM exigé par le chantier 03.
