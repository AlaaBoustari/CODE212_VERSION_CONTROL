package ma.uca.code212.projets;

import java.nio.file.Path;
import org.flywaydb.core.Flyway;
import org.postgresql.ds.PGSimpleDataSource;

public final class Projets {
    private Projets() {}

    public static void main(String[] args) throws Exception {
        switch (args[0]) {
            case "soumettre" -> afficher(depot().soumettre(args[1], args[2]));
            case "resultat" -> {
                var resultat = ClientBuild.JSON.readValue(Path.of(args[3]).toFile(), ResultatBuild.class);
                afficher(depot().enregistrerResultat(args[1], args[2], resultat));
            }
            case "digest" -> afficher(depot().enregistrerDigest(args[1], args[2], Integer.parseInt(args[3]), args[4]));
            default -> throw new IllegalArgumentException("Commande inconnue : " + args[0]);
        }
    }

    private static DepotSoumissions depot() {
        var source = new PGSimpleDataSource();
        source.setUrl(System.getenv("CODE212_DB_URL"));
        source.setUser(System.getenv("CODE212_DB_USER"));
        source.setPassword(System.getenv("CODE212_DB_PASSWORD"));
        Flyway.configure().dataSource(source).load().migrate();
        return new DepotSoumissions(source);
    }

    private static void afficher(Soumission soumission) throws Exception {
        System.out.println(ClientBuild.JSON.writeValueAsString(soumission));
    }
}
