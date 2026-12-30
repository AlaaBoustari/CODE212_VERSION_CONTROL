package ma.uca.code212.projets;

public record Soumission(String projet, String commit, Statut statut, Integer buildNumber, String digest) {
    public enum Statut {
        VERIFYING, TO_FIX, VERIFIED, DEPLOYING, READY, DEPLOY_FAILED
    }
}
