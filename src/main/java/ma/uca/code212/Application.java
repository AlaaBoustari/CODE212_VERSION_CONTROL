package ma.uca.code212;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.util.stream.Collectors;

public final class Application {
    private Application() {}

    public static void main(String[] args) throws IOException {
        int port = args.length == 0 ? 8080 : Integer.parseInt(args[0]);
        var serveur = demarrer(System.getenv().getOrDefault("CODE212_HTTP_HOST", "127.0.0.1"), port,
            lireDelai(System.getenv("DELAY_MS")));
        System.out.println("Code 212 : http://127.0.0.1:" + serveur.getAddress().getPort());
    }

    // DELAY_MS sert à la démonstration du chantier 5. Absent ou vide : aucun ralentissement.
    static long lireDelai(String valeur) {
        if (valeur == null || valeur.isBlank()) {
            return 0;
        }
        long delai = Long.parseLong(valeur.trim());
        if (delai < 0) {
            throw new IllegalArgumentException("DELAY_MS doit être positif ou nul");
        }
        return delai;
    }

    static HttpServer demarrer(String hote, int port, long delaiMs) throws IOException {
        var service = new ServiceReservations();
        var debut = LocalDateTime.of(2026, 12, 15, 9, 0);
        service.reserver("CAM-01", "Equipe demo", debut, debut.plusHours(1));

        var serveur = HttpServer.create(new InetSocketAddress(hote, port), 0);
        serveur.createContext("/health", exchange -> repondre(exchange, "/health", "ok\n"));
        serveur.createContext("/materiels", exchange -> {
            ralentir(delaiMs);
            var catalogue = service.catalogue().entrySet().stream()
                .sorted(java.util.Map.Entry.comparingByKey())
                .map(entree -> entree.getKey() + " " + entree.getValue())
                .collect(Collectors.joining("\n", "", "\n"));
            repondre(exchange, "/materiels", catalogue);
        });
        serveur.createContext("/reservations", exchange -> {
            ralentir(delaiMs);
            var liste = service.lister().stream()
                .map(Reservation::toString)
                .collect(Collectors.joining("\n", "", "\n"));
            repondre(exchange, "/reservations", liste);
        });
        serveur.start();
        return serveur;
    }

    // /health n'est pas ralenti : la version dégradée reste "saine" pour la sonde du chantier 4.
    private static void ralentir(long delaiMs) throws IOException {
        if (delaiMs == 0) {
            return;
        }
        try {
            Thread.sleep(delaiMs);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("Réponse interrompue", e);
        }
    }

    private static void repondre(HttpExchange exchange, String route, String contenu)
        throws IOException {
        try (exchange) {
            int statut = 200;
            if (!route.equals(exchange.getRequestURI().getPath())) {
                statut = 404;
                contenu = "Route inconnue\n";
            } else if (!"GET".equals(exchange.getRequestMethod())) {
                statut = 405;
                exchange.getResponseHeaders().set("Allow", "GET");
                contenu = "Méthode non autorisée\n";
            }
            byte[] donnees = contenu.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "text/plain; charset=UTF-8");
            exchange.sendResponseHeaders(statut, donnees.length);
            exchange.getResponseBody().write(donnees);
        }
    }
}
