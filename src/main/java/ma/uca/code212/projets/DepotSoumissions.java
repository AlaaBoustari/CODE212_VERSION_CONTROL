package ma.uca.code212.projets;

import java.sql.ResultSet;
import java.sql.SQLException;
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
