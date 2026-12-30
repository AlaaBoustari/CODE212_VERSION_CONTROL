-- Décision du validateur de démonstration, liée au commit, au build et au digest de la version.
CREATE TABLE product_label (
    projet TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    build_number INTEGER NOT NULL,
    digest TEXT NOT NULL,
    validateur TEXT NOT NULL CHECK (validateur <> ''),
    attribue_le TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (projet, commit_sha),
    FOREIGN KEY (projet, commit_sha) REFERENCES soumission (projet, commit_sha)
);
