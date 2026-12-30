package ma.uca.code212.projets;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import javax.sql.DataSource;

public final class DepotSoumissions {
    private final DataSource source;

    public DepotSoumissions(DataSource source) {
        this.source = source;
    }

    public Soumission soumettre(String projet, String commit) throws SQLException {
        ResultatBuild.validerCommit(commit);
        if (projet == null || projet.isBlank()) {
            throw new IllegalArgumentException("Projet manquant");
        }
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 INSERT INTO soumission (projet, commit_sha) VALUES (?, ?)
                 ON CONFLICT (projet, commit_sha) DO NOTHING
                 """)) {
            requete.setString(1, projet);
            requete.setString(2, commit);
            requete.executeUpdate();
        }
        return trouver(projet, commit);
    }

    public Soumission trouver(String projet, String commit) throws SQLException {
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 SELECT * FROM soumission WHERE projet = ? AND commit_sha = ?
                 """)) {
            requete.setString(1, projet);
            requete.setString(2, commit);
            return lireUne(requete.executeQuery(), "Soumission introuvable");
        }
    }

    public Soumission enregistrerResultat(String projet, String commit, ResultatBuild resultat) throws SQLException {
        if (!resultat.commit().equals(commit)) {
            throw new IllegalArgumentException("Le SHA du build ne correspond pas à la soumission");
        }
        var statut = resultat.passed() ? Soumission.Statut.VERIFIED : Soumission.Statut.TO_FIX;
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 UPDATE soumission SET statut = ?, build_number = ?
                 WHERE projet = ? AND commit_sha = ?
                   AND (statut = 'VERIFYING' OR (statut = ? AND build_number = ?))
                 RETURNING *
                 """)) {
            requete.setString(1, statut.name());
            requete.setInt(2, resultat.buildNumber());
            requete.setString(3, projet);
            requete.setString(4, commit);
            requete.setString(5, statut.name());
            requete.setInt(6, resultat.buildNumber());
            return lireUne(requete.executeQuery(), "Soumission introuvable ou résultat déjà enregistré");
        }
    }

    public Soumission enregistrerDigest(String projet, String commit, int buildNumber, String digest)
        throws SQLException {
        ResultatBuild.validerDigest(digest);
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 UPDATE soumission SET digest = ?
                 WHERE projet = ? AND commit_sha = ? AND build_number = ?
                   AND statut = 'VERIFIED' AND (digest IS NULL OR digest = ?)
                 RETURNING *
                 """)) {
            requete.setString(1, digest);
            requete.setString(2, projet);
            requete.setString(3, commit);
            requete.setInt(4, buildNumber);
            requete.setString(5, digest);
            return lireUne(requete.executeQuery(), "Le digest ne peut pas être associé à ce build");
        }
    }

    // L'autorisation conserve le digest déjà attesté ; elle ne permet jamais de le remplacer.
    public Soumission autoriserRecette(String projet, String commit, int buildNumber, String digest)
        throws SQLException {
        return transitionRecette(projet, commit, buildNumber, digest,
            Soumission.Statut.VERIFIED, Soumission.Statut.DEPLOYING);
    }

    public Soumission resultatRecette(String projet, String commit, int buildNumber, String digest,
                                      boolean saine) throws SQLException {
        return transitionRecette(projet, commit, buildNumber, digest, Soumission.Statut.DEPLOYING,
            saine ? Soumission.Statut.READY : Soumission.Statut.DEPLOY_FAILED);
    }

    // Seule une version READY reçoit le label. Une répétition renvoie la première décision.
    public ProductLabel attribuerLabel(String projet, String commit, int buildNumber, String digest,
                                       String validateur) throws SQLException {
        ResultatBuild.validerCommit(commit);
        ResultatBuild.validerDigest(digest);
        if (validateur == null || validateur.isBlank()) {
            throw new IllegalArgumentException("Validateur manquant");
        }
        var soumission = trouver(projet, commit);
        if (soumission.statut() != Soumission.Statut.READY) {
            throw new IllegalStateException("Product Label refusé : la version est " + soumission.statut()
                + ", READY attendu");
        }
        if (soumission.buildNumber() != buildNumber || !digest.equals(soumission.digest())) {
            throw new IllegalStateException("Product Label refusé : build ou digest différent de la version READY");
        }
        // READY est un état final : la condition est vérifiée à nouveau dans la même requête.
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 INSERT INTO product_label (projet, commit_sha, build_number, digest, validateur)
                 SELECT projet, commit_sha, build_number, digest, ? FROM soumission
                 WHERE projet = ? AND commit_sha = ? AND build_number = ? AND digest = ? AND statut = 'READY'
                 ON CONFLICT (projet, commit_sha) DO NOTHING
                 """)) {
            requete.setString(1, validateur);
            requete.setString(2, projet);
            requete.setString(3, commit);
            requete.setInt(4, buildNumber);
            requete.setString(5, digest);
            requete.executeUpdate();
        }
        return trouverLabel(projet, commit);
    }

    public ProductLabel trouverLabel(String projet, String commit) throws SQLException {
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 SELECT * FROM product_label WHERE projet = ? AND commit_sha = ?
                 """)) {
            requete.setString(1, projet);
            requete.setString(2, commit);
            try (var resultat = requete.executeQuery()) {
                if (!resultat.next()) {
                    throw new IllegalStateException("Aucun Product Label pour cette version");
                }
                return new ProductLabel(resultat.getString("projet"), resultat.getString("commit_sha"),
                    resultat.getInt("build_number"), resultat.getString("digest"),
                    resultat.getString("validateur"),
                    resultat.getObject("attribue_le", OffsetDateTime.class).toString());
            }
        }
    }

    private Soumission transitionRecette(String projet, String commit, int buildNumber, String digest,
                                         Soumission.Statut depart, Soumission.Statut arrivee) throws SQLException {
        ResultatBuild.validerCommit(commit);
        ResultatBuild.validerDigest(digest);
        try (var connexion = source.getConnection();
             var requete = connexion.prepareStatement("""
                 UPDATE soumission SET statut = ?
                 WHERE projet = ? AND commit_sha = ? AND build_number = ? AND digest = ?
                   AND statut IN (?, ?)
                 RETURNING *
                 """)) {
            requete.setString(1, arrivee.name());
            requete.setString(2, projet);
            requete.setString(3, commit);
            requete.setInt(4, buildNumber);
            requete.setString(5, digest);
            requete.setString(6, depart.name());
            requete.setString(7, arrivee.name());
            return lireUne(requete.executeQuery(), "Recette refusée : état, build ou digest incompatible");
        }
    }

    private Soumission lireUne(ResultSet resultat, String erreur) throws SQLException {
        try (resultat) {
            if (!resultat.next()) {
                throw new IllegalStateException(erreur);
            }
            return new Soumission(resultat.getString("projet"), resultat.getString("commit_sha"),
                Soumission.Statut.valueOf(resultat.getString("statut")),
                resultat.getObject("build_number", Integer.class), resultat.getString("digest"));
        }
    }
}
