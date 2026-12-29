# État désiré de la recette

`reservations.yaml` est produit par `ci/projets preparer-recette` à partir d'un résultat de build vert et de son manifeste de provenance. Il est intégré en Git uniquement après contrôle. Aucun digest fictif ni tag flottant n'est déployé. La première intégration crée ce fichier, les suivantes modifient le SHA, le build et le digest attestés. Le rollback restaure le fichier de la révision stable avec un nouveau commit Git.
