ALTER TABLE soumission DROP CONSTRAINT soumission_statut_check;
ALTER TABLE soumission ADD CONSTRAINT soumission_statut_check
    CHECK (statut IN ('VERIFYING', 'TO_FIX', 'VERIFIED', 'DEPLOYING', 'READY', 'DEPLOY_FAILED'));
