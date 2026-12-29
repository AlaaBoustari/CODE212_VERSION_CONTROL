package ma.uca.code212.projets;

import au.com.dius.pact.consumer.MockServer;
import au.com.dius.pact.consumer.dsl.PactDslJsonBody;
import au.com.dius.pact.consumer.dsl.PactDslWithProvider;
import au.com.dius.pact.consumer.junit5.PactConsumerTestExt;
import au.com.dius.pact.consumer.junit5.PactTestFor;
import au.com.dius.pact.core.model.PactSpecVersion;
import au.com.dius.pact.core.model.RequestResponsePact;
import au.com.dius.pact.core.model.annotations.Pact;
import java.net.URI;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import static org.junit.jupiter.api.Assertions.assertEquals;

@ExtendWith(PactConsumerTestExt.class)
@PactTestFor(providerName = "resultats-jenkins", pactVersion = PactSpecVersion.V3)
class ContratConsommateurTest {
    static final String COMMIT = "c".repeat(40);

    @Pact(consumer = "code212-projets")
    public RequestResponsePact resultat(PactDslWithProvider builder) {
        return builder.uponReceiving("le résultat du build")
            .method("GET").path("/build-result")
            .willRespondWith().status(200)
            .headers(Map.of("Content-Type", "application/json"))
            .body(new PactDslJsonBody().stringMatcher("commit", "[0-9a-f]{40}", COMMIT)
                .integerType("buildNumber", 42).booleanType("passed", true))
            .toPact();
    }

    @Test
    @PactTestFor(pactMethod = "resultat")
    void litLeResultatDuBuild(MockServer serveur) throws Exception {
        assertEquals(new ResultatBuild(COMMIT, 42, true),
            new ClientBuild().lire(URI.create(serveur.getUrl())));
    }
}
