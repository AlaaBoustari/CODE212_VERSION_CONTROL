package ma.uca.code212.projets;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class ProvenanceTest {
    @Test
    void accepteLaReferenceExacteEtRefuseUneAutreImage() throws Exception {
        var preuve = new Provenance("a".repeat(40), 12, "registre/code212", "sha256:" + "1".repeat(64));
        var chargee = ClientBuild.JSON.readValue(ClientBuild.JSON.writeValueAsString(preuve), Provenance.class);
        assertEquals(preuve, chargee);
        assertDoesNotThrow(() -> chargee.verifier(preuve.commit(), 12, preuve.reference()));
        assertThrows(IllegalArgumentException.class, () ->
            chargee.verifier(preuve.commit(), 12, preuve.image() + "@sha256:" + "2".repeat(64)));
        assertThrows(IllegalArgumentException.class, () -> chargee.verifier("b".repeat(40), 12, preuve.reference()));
        assertThrows(IllegalArgumentException.class, () -> chargee.verifier(preuve.commit(), 13, preuve.reference()));
    }
}
