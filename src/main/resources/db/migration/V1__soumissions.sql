CREATE TABLE soumission (
    projet TEXT NOT NULL,
    commit_sha TEXT NOT NULL CHECK (commit_sha ~ '^[0-9a-f]{40}$'),
    statut TEXT NOT NULL DEFAULT 'VERIFYING'
        CHECK (statut IN ('VERIFYING', 'TO_FIX', 'VERIFIED')),
    build_number INTEGER CHECK (build_number > 0),
    digest TEXT CHECK (digest ~ '^sha256:[0-9a-f]{64}$'),
    PRIMARY KEY (projet, commit_sha)
);
