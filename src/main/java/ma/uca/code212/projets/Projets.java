package ma.uca.code212.projets;

import java.nio.file.Path;
import java.nio.file.Files;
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
            case "provenance" -> {
                var metadata = ClientBuild.JSON.readTree(Path.of(args[4]).toFile());
                var provenance = new Provenance(args[1], Integer.parseInt(args[2]), args[3],
                    metadata.path("containerimage.digest").asText());
                ClientBuild.JSON.writerWithDefaultPrettyPrinter().writeValue(Path.of(args[5]).toFile(), provenance);
                System.out.println(provenance.reference());
            }
            case "verifier" -> {
                var provenance = ClientBuild.JSON.readValue(Path.of(args[1]).toFile(), Provenance.class);
                provenance.verifier(args[2], Integer.parseInt(args[3]), args[4]);
                System.out.println("Image vérifiée : " + provenance.reference());
            }
            case "preparer-recette" -> {
                var resultat = ClientBuild.JSON.readValue(Path.of(args[1]).toFile(), ResultatBuild.class);
                var provenance = ClientBuild.JSON.readValue(Path.of(args[2]).toFile(), Provenance.class);
                var manifeste = RecetteGitOps.preparer(resultat, provenance, args[3],
                    Integer.parseInt(args[4]), args[5]);
                Files.writeString(Path.of(args[6]), manifeste);
                System.out.println("Proposition de recette vérifiée : " + args[5]);
            }
            case "autoriser-recette" -> afficher(depot().autoriserRecette(args[1], args[2],
                Integer.parseInt(args[3]), args[4]));
            case "resultat-recette" -> {
                if (!args[5].equals("true") && !args[5].equals("false")) {
                    throw new IllegalArgumentException("État de santé attendu : true ou false");
                }
                afficher(depot().resultatRecette(args[1], args[2], Integer.parseInt(args[3]), args[4],
                    Boolean.parseBoolean(args[5])));
            }
            case "attribuer-label" -> afficher(depot().attribuerLabel(args[1], args[2],
                Integer.parseInt(args[3]), args[4], args[5]));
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

    private static void afficher(Object valeur) throws Exception {
        System.out.println(ClientBuild.JSON.writeValueAsString(valeur));
    }
}
