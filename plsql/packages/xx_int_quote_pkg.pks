CREATE OR REPLACE PACKAGE xx_int_quote_pkg AUTHID DEFINER AS
-- Entry point called by OIC (DB adapter via Agent) after staging a quote request.
-- Idempotent: rows not in NEW/RETRY status are ignored.
    PROCEDURE process (p_stg_id IN NUMBER);
END xx_int_quote_pkg;
/
