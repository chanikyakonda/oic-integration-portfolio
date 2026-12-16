CREATE OR REPLACE PACKAGE BODY xx_int_error_pkg AS

    FUNCTION log_error (
        p_integration_code IN VARCHAR2,
        p_fault_class      IN VARCHAR2,
        p_error_message    IN VARCHAR2,
        p_business_key     IN VARCHAR2 DEFAULT NULL,
        p_error_code       IN VARCHAR2 DEFAULT NULL,
        p_oic_instance_id  IN VARCHAR2 DEFAULT NULL,
        p_payload          IN CLOB     DEFAULT NULL
    ) RETURN NUMBER
    IS
        PRAGMA AUTONOMOUS_TRANSACTION;
        l_error_id xx_int_errors.error_id%TYPE;
    BEGIN
        INSERT INTO xx_int_errors (
            integration_code, business_key, oic_instance_id,
            fault_class, error_code, error_message, payload
        ) VALUES (
            p_integration_code, p_business_key, p_oic_instance_id,
            UPPER(p_fault_class), p_error_code, SUBSTR(p_error_message, 1, 4000), p_payload
        )
        RETURNING error_id INTO l_error_id;

        COMMIT;
        RETURN l_error_id;
    END log_error;

    PROCEDURE mark_for_retry (p_error_id IN NUMBER, p_user IN VARCHAR2) IS
        l_retries xx_int_errors.retry_count%TYPE;
    BEGIN
        SELECT retry_count INTO l_retries
          FROM xx_int_errors
         WHERE error_id = p_error_id
           FOR UPDATE;

        IF l_retries >= c_max_retries THEN
            raise_application_error(-20001,
                'Error ' || p_error_id || ' exceeded ' || c_max_retries ||
                ' retries. Investigate as a poison message.');
        END IF;

        UPDATE xx_int_errors
           SET status      = 'RETRY',
               retry_count = retry_count + 1,
               resolved_by = p_user
         WHERE error_id = p_error_id;
    END mark_for_retry;

    PROCEDURE resolve (p_error_id IN NUMBER, p_user IN VARCHAR2) IS
    BEGIN
        UPDATE xx_int_errors
           SET status      = 'RESOLVED',
               resolved_at = SYSTIMESTAMP,
               resolved_by = p_user
         WHERE error_id = p_error_id;
    END resolve;

    FUNCTION fnd_messages (p_msg_count IN NUMBER) RETURN VARCHAR2 IS
        l_out VARCHAR2(4000);
    BEGIN
        FOR i IN 1 .. NVL(p_msg_count, 0) LOOP
            l_out := SUBSTR(l_out || CASE WHEN l_out IS NOT NULL THEN ' | ' END ||
                            fnd_msg_pub.get(p_msg_index => i, p_encoded => fnd_api.g_false),
                            1, 4000);
        END LOOP;
        RETURN l_out;
    END fnd_messages;

END xx_int_error_pkg;
/
