package ma.uca.code212.projets;

public record Provenance(String commit, int buildNumber, String image, String digest) {
    public Provenance {
        new ResultatBuild(commit, buildNumber, true);
        ResultatBuild.validerDigest(digest);
        if (image == null || image.isBlank() || image.contains("@")) {
            throw new IllegalArgumentException("Nom de dépôt OCI invalide");
        }
    }

    public String reference() {
        return image + "@" + digest;
    }

    public void verifier(String commitAttendu, int buildAttendu, String imageCandidate) {
        if (!commit.equals(commitAttendu) || buildNumber != buildAttendu || !reference().equals(imageCandidate)) {
            throw new IllegalArgumentException("Promotion refusée pour " + imageCandidate
                + ". Image attendue : " + reference() + " (commit " + commit + ", build " + buildNumber + ")");
        }
    }
}
