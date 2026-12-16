-- =============================================================================
-- XX_INT integration schema objects (mock / portfolio version)
-- Staging for inbound quotes + central error hospital.
-- =============================================================================

CREATE SEQUENCE xx_int_quote_stg_s START WITH 1 NOCACHE;
CREATE SEQUENCE xx_int_errors_s    START WITH 1 NOCACHE;

-- -----------------------------------------------------------------------------
-- Inbound quote staging (one row per Salesforce submission)
-- -----------------------------------------------------------------------------
CREATE TABLE xx_int_quote_stg (
    stg_id            NUMBER         DEFAULT xx_int_quote_stg_s.NEXTVAL PRIMARY KEY,
    correlation_id    VARCHAR2(36)   NOT NULL,
    source_ref        VARCHAR2(18)   NOT NULL,            -- Salesforce Opportunity Id
    source_version    NUMBER         DEFAULT 1 NOT NULL,
    sf_account_id     VARCHAR2(18)   NOT NULL,
    currency_code     VARCHAR2(3)    NOT NULL,
    total_amount      NUMBER(18,2),
    payload           CLOB           CHECK (payload IS JSON),
    status            VARCHAR2(20)   DEFAULT 'NEW' NOT NULL
                      CHECK (status IN ('NEW','PROCESSING','CREATED','FAILED','RETRY')),
    quote_number      VARCHAR2(50),
    error_message     VARCHAR2(4000),
    oic_instance_id   VARCHAR2(100),
    creation_date     DATE           DEFAULT SYSDATE NOT NULL,
    last_update_date  DATE           DEFAULT SYSDATE NOT NULL,
    CONSTRAINT xx_int_quote_stg_uk UNIQUE (source_ref, source_version)  -- idempotency
);

CREATE INDEX xx_int_quote_stg_n1 ON xx_int_quote_stg (status, last_update_date);

-- -----------------------------------------------------------------------------
-- Central error hospital (shared by every integration)
-- -----------------------------------------------------------------------------
CREATE TABLE xx_int_errors (
    error_id          NUMBER         DEFAULT xx_int_errors_s.NEXTVAL PRIMARY KEY,
    integration_code  VARCHAR2(50)   NOT NULL,
    business_key      VARCHAR2(200),
    oic_instance_id   VARCHAR2(100),
    fault_class       VARCHAR2(20)   NOT NULL
                      CHECK (fault_class IN ('TRANSIENT','BUSINESS','CONTRACT','SYSTEM')),
    error_code        VARCHAR2(100),
    error_message     VARCHAR2(4000) NOT NULL,
    payload           CLOB,
    status            VARCHAR2(20)   DEFAULT 'NEW' NOT NULL
                      CHECK (status IN ('NEW','RETRY','RESOLVED','IGNORED')),
    retry_count       NUMBER         DEFAULT 0 NOT NULL,
    created_at        TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL,
    resolved_at       TIMESTAMP,
    resolved_by       VARCHAR2(100)
);

CREATE INDEX xx_int_errors_n1 ON xx_int_errors (integration_code, status);
CREATE INDEX xx_int_errors_n2 ON xx_int_errors (business_key);
