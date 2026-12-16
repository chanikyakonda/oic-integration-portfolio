CREATE OR REPLACE PACKAGE xx_int_error_pkg AUTHID DEFINER AS
-- =============================================================================
-- Central error hospital API. Called by every OIC integration's fault handler
-- and by PL/SQL wrappers. Logging is autonomous so it survives a rollback.
-- =============================================================================

    c_max_retries CONSTANT PLS_INTEGER := 5;

    FUNCTION log_error (
        p_integration_code IN VARCHAR2,
        p_fault_class      IN VARCHAR2,
        p_error_message    IN VARCHAR2,
        p_business_key     IN VARCHAR2 DEFAULT NULL,
        p_error_code       IN VARCHAR2 DEFAULT NULL,
        p_oic_instance_id  IN VARCHAR2 DEFAULT NULL,
        p_payload          IN CLOB     DEFAULT NULL
    ) RETURN NUMBER;

    -- Ops marks a fixed error for reprocessing. Refuses past c_max_retries.
    PROCEDURE mark_for_retry (p_error_id IN NUMBER, p_user IN VARCHAR2);

    PROCEDURE resolve (p_error_id IN NUMBER, p_user IN VARCHAR2);

    -- Flattens the FND message stack into one readable string.
    FUNCTION fnd_messages (p_msg_count IN NUMBER) RETURN VARCHAR2;

END xx_int_error_pkg;
/
