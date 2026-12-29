package ma.uca.code212.projets;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RecetteGitOpsTest {
    private static final String SHA = "a".repeat(40);
    private static final String DIGEST = "sha256:" + "1".repeat(64);
    private final Provenance preuve = new Provenance(SHA, 4, "registre:5000/code212/reservations", DIGEST);
    private final ResultatBuild resultat = new ResultatBuild(SHA, 4, true);

    @Test
    void manifestePointeSurLeDigestAttesteEtControleHealth() {
        String yaml = RecetteGitOps.preparer(resultat, preuve, SHA, 4, preuve.reference());
        assertTrue(yaml.contains("image: \"" + preuve.reference() + "\""));
        assertTrue(yaml.contains("source-commit: \"" + SHA + "\""));
        assertTrue(yaml.contains("build-number: \"4\""));
        assertTrue(yaml.contains("readinessProbe:"));
        assertTrue(yaml.contains("livenessProbe:"));
        assertTrue(yaml.contains("path: /health"));
        assertTrue(yaml.contains("kind: Service"));
    }

    @Test
    void refuseLaPromotionSansBuildVertOuSiLeDigestDiffere() {
        assertThrows(IllegalArgumentException.class, () -> RecetteGitOps.preparer(
            new ResultatBuild(SHA, 4, false), preuve, SHA, 4, preuve.reference()));
        assertThrows(IllegalArgumentException.class, () -> RecetteGitOps.preparer(
            resultat, preuve, SHA, 4, preuve.image() + "@sha256:" + "2".repeat(64)));
        assertThrows(IllegalArgumentException.class, () -> RecetteGitOps.preparer(
            resultat, preuve, SHA, 5, preuve.reference()));
        assertThrows(IllegalArgumentException.class, () -> RecetteGitOps.preparer(
            resultat, preuve, SHA, 4, preuve.image() + ":latest"));
    }
}
