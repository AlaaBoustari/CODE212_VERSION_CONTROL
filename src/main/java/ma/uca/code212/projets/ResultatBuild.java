package ma.uca.code212.projets;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

@JsonIgnoreProperties(ignoreUnknown = true)
public record ResultatBuild(
    @JsonProperty(required = true) String commit,
    @JsonProperty(required = true) int buildNumber,
    @JsonProperty(required = true) boolean passed
) {
    public ResultatBuild {
        validerCommit(commit);
        if (buildNumber < 1) {
            throw new IllegalArgumentException("Numéro de build invalide");
        }
    }

    static void validerCommit(String commit) {
        if (commit == null || !commit.matches("[0-9a-f]{40}")) {
            throw new IllegalArgumentException("SHA Git invalide");
        }
    }

    static void validerDigest(String digest) {
        if (digest == null || !digest.matches("sha256:[0-9a-f]{64}")) {
            throw new IllegalArgumentException("Digest OCI invalide");
        }
    }
}
