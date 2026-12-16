CREATE OR REPLACE PACKAGE BODY xx_int_quote_pkg AS
-- =============================================================================
-- Stage-then-apply wrapper for Salesforce Opportunity -> EBS ASO Quote.
-- ILLUSTRATIVE: the ASO_QUOTE_PUB.Create_Quote call is trimmed to the
-- parameters that matter for the pattern. Check the API spec for your
-- EBS patch level before using.
-- =============================================================================

    c_integration CONSTANT VARCHAR2(30) := 'SF_OPP_TO_QUOTE';

    PROCEDURE set_status (p_stg_id IN NUMBER, p_status IN VARCHAR2,
                          p_quote_number IN VARCHAR2 DEFAULT NULL,
                          p_error IN VARCHAR2 DEFAULT NULL) IS
    BEGIN
        UPDATE xx_int_quote_stg
           SET status           = p_status,
               quote_number     = NVL(p_quote_number, quote_number),
               error_message    = p_error,
               last_update_date = SYSDATE
         WHERE stg_id = p_stg_id;
    END set_status;

    PROCEDURE process (p_stg_id IN NUMBER) IS
        l_stg            xx_int_quote_stg%ROWTYPE;
        l_hdr            aso_quote_pub.qte_header_rec_type;
        l_lines          aso_quote_pub.qte_line_tbl_type;
        x_hdr            aso_quote_pub.qte_header_rec_type;
        x_lines          aso_quote_pub.qte_line_tbl_type;
        x_return_status  VARCHAR2(1);
        x_msg_count      NUMBER;
        x_msg_data       VARCHAR2(4000);
        l_err_id         NUMBER;
        i                PLS_INTEGER := 0;
        e_row_locked     EXCEPTION;
        PRAGMA EXCEPTION_INIT(e_row_locked, -54);
    BEGIN
        -- Lock the row; skip if another instance already took it.
        SELECT * INTO l_stg
          FROM xx_int_quote_stg
         WHERE stg_id = p_stg_id
           AND status IN ('NEW', 'RETRY')
           FOR UPDATE NOWAIT;

        set_status(p_stg_id, 'PROCESSING');

        -- Apps context comes from environment lookups, never hard-coded.
        xx_int_env_pkg.apps_initialize(c_integration);

        -- Header
        l_hdr.cust_account_id   := xx_int_lookup_pkg.ebs_customer(l_stg.sf_account_id);
        l_hdr.currency_code     := l_stg.currency_code;
        l_hdr.quote_source_code := 'SALESFORCE';
        l_hdr.attribute1        := l_stg.source_ref;

        -- Lines straight from the JSON payload
        FOR r IN (
            SELECT jt.item_number, jt.quantity, jt.unit_price
              FROM JSON_TABLE(l_stg.payload, '$.lines[*]'
                     COLUMNS (item_number VARCHAR2(40) PATH '$.itemNumber',
                              quantity    NUMBER       PATH '$.quantity',
                              unit_price  NUMBER       PATH '$.unitPrice')) jt
        ) LOOP
            i := i + 1;
            l_lines(i).operation_code    := 'CREATE';
            l_lines(i).inventory_item_id := xx_int_lookup_pkg.item_id(r.item_number);
            l_lines(i).quantity          := r.quantity;
            l_lines(i).line_list_price   := r.unit_price;
        END LOOP;

        aso_quote_pub.create_quote(
            p_api_version_number => 1.0,
            p_init_msg_list      => fnd_api.g_true,
            p_commit             => fnd_api.g_false,
            p_qte_header_rec     => l_hdr,
            p_qte_line_tbl       => l_lines,
            x_qte_header_rec     => x_hdr,
            x_qte_line_tbl       => x_lines,
            x_return_status      => x_return_status,
            x_msg_count          => x_msg_count,
            x_msg_data           => x_msg_data
            -- remaining optional IN/OUT tables omitted for clarity
        );

        IF x_return_status = fnd_api.g_ret_sts_success THEN
            set_status(p_stg_id, 'CREATED', p_quote_number => x_hdr.quote_number);
            COMMIT;
        ELSE
            ROLLBACK;
            x_msg_data := xx_int_error_pkg.fnd_messages(x_msg_count);
            set_status(p_stg_id, 'FAILED', p_error => x_msg_data);
            COMMIT;
            l_err_id := xx_int_error_pkg.log_error(
                p_integration_code => c_integration,
                p_fault_class      => 'BUSINESS',
                p_error_message    => x_msg_data,
                p_business_key     => l_stg.source_ref,
                p_oic_instance_id  => l_stg.oic_instance_id,
                p_payload          => l_stg.payload);
        END IF;

    EXCEPTION
        WHEN NO_DATA_FOUND OR e_row_locked THEN
            NULL;  -- already processed, not eligible, or in flight: idempotent no-op
        WHEN OTHERS THEN
            ROLLBACK;
            set_status(p_stg_id, 'FAILED', p_error => SQLERRM);
            COMMIT;
            l_err_id := xx_int_error_pkg.log_error(
                p_integration_code => c_integration,
                p_fault_class      => 'SYSTEM',
                p_error_message    => SQLERRM || ' @ ' || DBMS_UTILITY.format_error_backtrace,
                p_business_key     => l_stg.source_ref);
            RAISE;
    END process;

END xx_int_quote_pkg;
/
