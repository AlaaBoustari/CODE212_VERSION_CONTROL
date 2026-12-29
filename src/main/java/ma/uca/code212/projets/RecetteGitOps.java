package ma.uca.code212.projets;

/** Prépare uniquement une proposition GitOps, jamais une modification du cluster. */
public final class RecetteGitOps {
    private RecetteGitOps() {}

    public static String preparer(ResultatBuild resultat, Provenance provenance,
                                  String commit, int build, String reference) {
        if (!resultat.passed() || !resultat.commit().equals(commit) || resultat.buildNumber() != build) {
            throw new IllegalArgumentException("Recette refusée : build non validé ou autre révision");
        }
        provenance.verifier(commit, build, reference);
        // Validation stricte avant interpolation YAML : aucun tag flottant, espace ou caractère YAML.
        if (!reference.matches("[a-zA-Z0-9][a-zA-Z0-9.\\-:/_]*@sha256:[0-9a-f]{64}")) {
            throw new IllegalArgumentException("Référence OCI par digest invalide");
        }
        return """
            apiVersion: apps/v1
            kind: Deployment
            metadata:
              name: reservations
              namespace: code212-recette
            spec:
              replicas: 1
              selector:
                matchLabels:
                  app: reservations
              template:
                metadata:
                  labels:
                    app: reservations
                  annotations:
                    code212.ma/source-commit: "%s"
                    code212.ma/build-number: "%d"
                    code212.ma/expected-digest: "%s"
                spec:
                  containers:
                    - name: reservations
                      image: "%s"
                      imagePullPolicy: Always
                      ports:
                        - name: http
                          containerPort: 8080
                      readinessProbe:
                        httpGet:
                          path: /health
                          port: http
                        periodSeconds: 5
                        failureThreshold: 3
                      livenessProbe:
                        httpGet:
                          path: /health
                          port: http
                        initialDelaySeconds: 10
                        periodSeconds: 10
            ---
            apiVersion: v1
            kind: Service
            metadata:
              name: reservations
              namespace: code212-recette
            spec:
              selector:
                app: reservations
              ports:
                - name: http
                  port: 8080
                  targetPort: http
              type: ClusterIP
            """.formatted(commit, build, provenance.digest(), reference);
    }
}
