package ma.uca.code212.projets;

/** Décision d'attribution : elle reste liée au commit, au build et au digest de la version. */
public record ProductLabel(String projet, String commit, int buildNumber, String digest,
                           String validateur, String attribueLe) {}
