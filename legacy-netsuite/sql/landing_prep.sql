-- Landing → prep pattern for legacy order sync (Oracle SQL; mock object names).
-- Landing keeps the raw extract exactly as received; prep holds one row per order in NetSuite shape.

CREATE TABLE lnd_legacy_order_raw (
    file_name     VARCHAR2(200)  NOT NULL,
    line_no       NUMBER         NOT NULL,
    raw_record    VARCHAR2(400)  NOT NULL,
    loaded_at     TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT lnd_legacy_order_raw_pk PRIMARY KEY (file_name, line_no)
);

CREATE TABLE prp_ns_order (
    order_no        VARCHAR2(10)   NOT NULL,
    record_type     VARCHAR2(20)   NOT NULL,   -- salesOrder | transferOrder
    external_id     VARCHAR2(40)   NOT NULL,
    payload         CLOB           CHECK (payload IS JSON),
    fingerprint     CHAR(64)       NOT NULL,   -- sha256 of the canonical order
    sync_action     VARCHAR2(10)   NOT NULL,   -- CREATE | UPDATE | SKIP
    sync_status     VARCHAR2(10)   DEFAULT 'PENDING' NOT NULL,  -- PENDING | SENT | FAILED
    ns_internal_id  NUMBER,
    error_message   VARCHAR2(4000),
    last_synced_at  TIMESTAMP,
    CONSTRAINT prp_ns_order_pk PRIMARY KEY (order_no),
    CONSTRAINT prp_ns_order_eid_uk UNIQUE (external_id)
);

-- Delta load: only orders whose fingerprint changed become work for the sync job.
MERGE INTO prp_ns_order t
USING (SELECT :order_no AS order_no, :record_type AS record_type, :external_id AS external_id,
              :payload AS payload, :fingerprint AS fingerprint FROM dual) s
   ON (t.order_no = s.order_no)
 WHEN MATCHED THEN UPDATE
      SET t.payload = s.payload, t.fingerprint = s.fingerprint,
          t.sync_action = 'UPDATE', t.sync_status = 'PENDING', t.error_message = NULL
    WHERE t.fingerprint <> s.fingerprint
 WHEN NOT MATCHED THEN INSERT (order_no, record_type, external_id, payload, fingerprint, sync_action)
      VALUES (s.order_no, s.record_type, s.external_id, s.payload, s.fingerprint, 'CREATE');

-- Work queue for the sync job.
SELECT order_no, record_type, external_id, payload
  FROM prp_ns_order
 WHERE sync_status IN ('PENDING', 'FAILED')
 ORDER BY CASE record_type WHEN 'transferOrder' THEN 2 ELSE 1 END, order_no;
