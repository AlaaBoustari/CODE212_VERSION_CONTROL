package ma.uca.code212.projets;

import au.com.dius.pact.provider.junit5.HttpTestTarget;
import au.com.dius.pact.provider.junit5.PactVerificationContext;
import au.com.dius.pact.provider.junit5.PactVerificationInvocationContextProvider;
import au.com.dius.pact.provider.junitsupport.Provider;
import au.com.dius.pact.provider.junitsupport.loader.PactFolder;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.TestTemplate;
import org.junit.jupiter.api.extension.ExtendWith;

@Provider("resultats-jenkins")
@PactFolder("target/pacts")
class ContratFournisseurTest {
    private HttpServer serveur;

    @BeforeEach
    void demarrer(PactVerificationContext contexte) throws IOException {
        serveur = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        serveur.createContext("/build-result", exchange -> {
            try (exchange) {
                var corps = new LinkedHashMap<String, Object>(Map.of("buildNumber", 42, "passed", true));
                if (!Boolean.getBoolean("demo.pact.sansCommit")) {
                    corps.put("commit", ContratConsommateurTest.COMMIT);
                }
                byte[] json = ClientBuild.JSON.writeValueAsBytes(corps);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, json.length);
                exchange.getResponseBody().write(json);
            }
        });
        serveur.start();
        contexte.setTarget(new HttpTestTarget("127.0.0.1", serveur.getAddress().getPort()));
    }

    @TestTemplate
    @ExtendWith(PactVerificationInvocationContextProvider.class)
    void verifier(PactVerificationContext contexte) {
        contexte.verifyInteraction();
    }

    @AfterEach
    void arreter() {
        serveur.stop(0);
    }
}
