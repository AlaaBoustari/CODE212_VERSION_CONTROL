package ma.uca.code212.projets;

import java.sql.SQLException;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.postgresql.ds.PGSimpleDataSource;
import org.testcontainers.containers.PostgreSQLContainer;

import static org.junit.jupiter.api.Assertions.*;

class DepotSoumissionsTest {
    private static final String V1 = "a".repeat(40);
    private static final String V2 = "b".repeat(40);
    private static final String DIGEST = "sha256:" + "1".repeat(64);
    private static final String SCHEMA = "test_" + UUID.randomUUID().toString().replace("-", "");
    private static PostgreSQLContainer<?> postgres;
    private static PGSimpleDataSource source;

    @BeforeAll
    static void migrer() {
        source = new PGSimpleDataSource();
        String url = System.getenv("CODE212_TEST_DB_URL");
        if (url == null || url.isBlank()) {
            postgres = new PostgreSQLContainer<>("postgres:16-alpine");
            postgres.start();
            source.setUrl(postgres.getJdbcUrl());
            source.setUser(postgres.getUsername());
            source.setPassword(postgres.getPassword());
        } else {
            source.setUrl(url);
            source.setUser(System.getenv("CODE212_TEST_DB_USER"));
            source.setPassword(System.getenv("CODE212_TEST_DB_PASSWORD"));
        }
        String migrations = Boolean.getBoolean("demo.migration.invalide")
            ? "classpath:db/migration-invalide" : "classpath:db/migration";
        Flyway.configure().dataSource(source).schemas(SCHEMA).locations(migrations).load().migrate();
        source.setCurrentSchema(SCHEMA);
    }

    @AfterAll
    static void fermer() throws SQLException {
        if (postgres != null) {
            postgres.stop();
        } else if (source != null) {
            source.setCurrentSchema("public");
            try (var connexion = source.getConnection(); var requete = connexion.createStatement()) {
                requete.execute("DROP SCHEMA IF EXISTS " + SCHEMA + " CASCADE");
            }
        }
    }

    @Test
    void separeV1DeV2EtConserveLeDigest() throws SQLException {
        var depot = new DepotSoumissions(source);
        assertEquals(Soumission.Statut.VERIFYING, depot.soumettre("reservations", V1).statut());
        depot.enregistrerResultat("reservations", V1, new ResultatBuild(V1, 1, false));
        depot.soumettre("reservations", V2);
        depot.enregistrerResultat("reservations", V2, new ResultatBuild(V2, 2, true));
        depot.enregistrerDigest("reservations", V2, 2, DIGEST);
        assertEquals(Soumission.Statut.TO_FIX, depot.trouver("reservations", V1).statut());
        assertEquals(new Soumission("reservations", V2, Soumission.Statut.VERIFIED, 2, DIGEST),
            new DepotSoumissions(source).trouver("reservations", V2));
        assertThrows(IllegalStateException.class, () -> depot.enregistrerDigest("reservations", V1, 1, DIGEST));
    }

    @Test
    void refuseLeResultatDUnAutreCommit() throws SQLException {
        var depot = new DepotSoumissions(source);
        var soumission = depot.soumettre("autre-commit", V1);
        assertThrows(IllegalArgumentException.class, () ->
            depot.enregistrerResultat("autre-commit", V1, new ResultatBuild(V2, 1, true)));
        assertEquals(soumission, depot.trouver("autre-commit", V1));
    }

    @Test
    void laRepetitionDuMemeResultatNeChangeRien() throws SQLException {
        var depot = new DepotSoumissions(source);
        depot.soumettre("repetition", V2);
        var build = new ResultatBuild(V2, 2, true);
        var premier = depot.enregistrerResultat("repetition", V2, build);
        assertEquals(premier, depot.enregistrerResultat("repetition", V2, build));
        assertEquals(premier, depot.soumettre("repetition", V2));
        assertThrows(IllegalStateException.class, () ->
            depot.enregistrerResultat("repetition", V2, new ResultatBuild(V2, 2, false)));
    }

    @Test
    void recetteProtegeLeDigestEtEnregistreLaSante() throws SQLException {
        var depot = new DepotSoumissions(source);
        String projet = "recette";
        depot.soumettre(projet, V2);
        depot.enregistrerResultat(projet, V2, new ResultatBuild(V2, 8, true));
        assertThrows(IllegalStateException.class, () -> depot.autoriserRecette(projet, V2, 8, DIGEST));
        depot.enregistrerDigest(projet, V2, 8, DIGEST);
        assertThrows(IllegalStateException.class, () -> depot.resultatRecette(projet, V2, 8, DIGEST, true));
        assertThrows(IllegalStateException.class, () -> depot.autoriserRecette(projet, V2, 8, "sha256:" + "2".repeat(64)));
        assertEquals(Soumission.Statut.DEPLOYING, depot.autoriserRecette(projet, V2, 8, DIGEST).statut());
        assertEquals(Soumission.Statut.READY, depot.resultatRecette(projet, V2, 8, DIGEST, true).statut());
        assertThrows(IllegalStateException.class, () -> depot.resultatRecette(projet, V2, 8, DIGEST, false));
        assertEquals(DIGEST, depot.trouver(projet, V2).digest());
        depot.soumettre(projet, V1);
        depot.enregistrerResultat(projet, V1, new ResultatBuild(V1, 9, true));
        depot.enregistrerDigest(projet, V1, 9, DIGEST);
        depot.autoriserRecette(projet, V1, 9, DIGEST);
        assertEquals(Soumission.Statut.DEPLOY_FAILED, depot.resultatRecette(projet, V1, 9, DIGEST, false).statut());
    }
}
