package ma.uca.code212;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class ApplicationTest {
    private final HttpClient client = HttpClient.newHttpClient();

    @Test
    void delaiAbsentOuVideNeRalentitPas() {
        assertEquals(0, Application.lireDelai(null));
        assertEquals(0, Application.lireDelai(" "));
        assertEquals(400, Application.lireDelai("400"));
    }

    @Test
    void refuseUnDelaiInvalide() {
        assertThrows(IllegalArgumentException.class, () -> Application.lireDelai("-1"));
        assertThrows(IllegalArgumentException.class, () -> Application.lireDelai("lent"));
    }

    @Test
    void ralentitLesRoutesMetierSansChangerLeurReponse() throws Exception {
        var stable = Application.demarrer("127.0.0.1", 0, 0);
        var degradee = Application.demarrer("127.0.0.1", 0, 300);
        try {
            for (String route : new String[] {"/materiels", "/reservations"}) {
                var attendue = appeler(stable.getAddress().getPort(), route);
                long debut = System.nanoTime();
                var lente = appeler(degradee.getAddress().getPort(), route);
                long dureeMs = (System.nanoTime() - debut) / 1_000_000;
                assertEquals(200, lente.statusCode());
                assertEquals(attendue.body(), lente.body());
                assertTrue(dureeMs >= 290, route + " a répondu en " + dureeMs + " ms");
            }
            assertEquals("ok\n", appeler(degradee.getAddress().getPort(), "/health").body());
        } finally {
            stable.stop(0);
            degradee.stop(0);
        }
    }

    private HttpResponse<String> appeler(int port, String route) throws Exception {
        var requete = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + route)).build();
        return client.send(requete, HttpResponse.BodyHandlers.ofString());
    }
}
