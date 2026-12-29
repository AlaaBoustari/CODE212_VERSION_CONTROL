package ma.uca.code212.projets;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

public final class ClientBuild {
    static final ObjectMapper JSON = new ObjectMapper()
        .enable(DeserializationFeature.FAIL_ON_NULL_FOR_PRIMITIVES);

    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();

    public ResultatBuild lire(URI fournisseur) throws IOException, InterruptedException {
        var requete = HttpRequest.newBuilder(fournisseur.resolve("/build-result"))
            .timeout(Duration.ofSeconds(5)).GET().build();
        var reponse = http.send(requete, HttpResponse.BodyHandlers.ofString());
        if (reponse.statusCode() != 200) {
            throw new IOException("Le fournisseur a répondu HTTP " + reponse.statusCode());
        }
        return JSON.readValue(reponse.body(), ResultatBuild.class);
    }
}
