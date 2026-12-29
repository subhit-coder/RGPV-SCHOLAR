CREATE FUNCTION scholar.claim_extraction(only_job uuid)
RETURNS TABLE(job_id uuid, version_id uuid, attempt integer, ticket_id uuid,
              checksum text, byte_size integer, page_count integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
BEGIN
    -- Expired final attempts require explicit operator intervention.
    WITH expired AS (
        SELECT j.id FROM scholar.ingestion_jobs j
        WHERE j.idempotency_key='extract:' || j.document_version_id::text
          AND (only_job IS NULL OR j.id=only_job)
          AND j.state='running' AND j.attempts>=3 AND j.lease_until<=clock_timestamp()
        ORDER BY j.created_at,j.id LIMIT 10 FOR UPDATE SKIP LOCKED
    )
    UPDATE scholar.ingestion_jobs j
       SET state='failed',error_code='lease_expired',lease_until=NULL
    FROM expired e WHERE j.id=e.id;

    RETURN QUERY
    WITH candidate AS (
        SELECT j.id,t.id AS upload_id,t.sha256,t.byte_size,t.page_count
        FROM scholar.ingestion_jobs j
        JOIN scholar.document_versions d ON d.id=j.document_version_id
        JOIN scholar.upload_tickets t ON t.document_version_id=d.id AND d.sha256=t.sha256
        WHERE j.idempotency_key='extract:' || d.id::text
          AND (only_job IS NULL OR j.id=only_job)
          AND d.review_status='draft' AND d.publication_status='unpublished'
          AND d.storage_key='pdf/' || t.id::text || '.pdf'
          AND t.completed_at IS NOT NULL
          AND ((j.state='queued' AND (j.lease_until IS NULL OR j.lease_until<=clock_timestamp()))
            OR (j.state='running' AND j.lease_until<=clock_timestamp() AND j.attempts<3))
        ORDER BY j.created_at,j.id LIMIT 1 FOR UPDATE OF j SKIP LOCKED
    )
    UPDATE scholar.ingestion_jobs j
       SET state='running',attempts=j.attempts+1,error_code=NULL,
           lease_until=clock_timestamp()+interval '10 minutes'
    FROM candidate c WHERE j.id=c.id
    RETURNING j.id,j.document_version_id,j.attempts,c.upload_id,c.sha256::text,
              c.byte_size,c.page_count;
END;
$body$;
-- next
CREATE FUNCTION scholar.save_extraction(job uuid, attempt integer, pages jsonb)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    version_id uuid;
    expected integer;
BEGIN
    SELECT d.id,t.page_count INTO version_id,expected
      FROM scholar.ingestion_jobs j
      JOIN scholar.document_versions d ON d.id=j.document_version_id
      JOIN scholar.upload_tickets t ON t.document_version_id=d.id
     WHERE j.id=job AND j.attempts=attempt AND j.state='running'
       AND j.idempotency_key='extract:' || d.id::text AND j.lease_until>clock_timestamp()
       AND d.review_status='draft' AND d.publication_status='unpublished'
     FOR UPDATE OF j,d;
    IF NOT FOUND THEN RETURN false; END IF;
    IF pages IS NULL OR jsonb_typeof(pages)<>'array' OR jsonb_array_length(pages)<>expected
       OR EXISTS (
         SELECT 1 FROM jsonb_array_elements(pages) WITH ORDINALITY AS x(p,n)
         WHERE p->'page_number' IS DISTINCT FROM to_jsonb(n)
            OR jsonb_typeof(p->'raw_text') IS DISTINCT FROM 'string'
            OR jsonb_typeof(p->'cleaned_text') IS DISTINCT FROM 'string'
            OR jsonb_typeof(p->'used_ocr') IS DISTINCT FROM 'boolean'
            OR length(p->>'raw_text')>200000 OR length(p->>'cleaned_text')>200000
       ) OR NOT EXISTS (
         SELECT 1 FROM jsonb_array_elements(pages) AS x(p)
         WHERE length(btrim(p->>'cleaned_text'))>0
       ) THEN
        RAISE EXCEPTION 'Invalid extracted page batch' USING ERRCODE='22023';
    END IF;
    -- Deliberately no upsert. Worker output cannot replace reviewed page text.
    INSERT INTO scholar.document_pages(document_version_id,page_number,raw_text,cleaned_text,used_ocr)
    SELECT version_id,p.page_number,p.raw_text,p.cleaned_text,p.used_ocr
    FROM jsonb_to_recordset(pages) AS p(page_number integer,raw_text text,
                                        cleaned_text text,used_ocr boolean);
    UPDATE scholar.ingestion_jobs SET state='review_required',lease_until=NULL,error_code=NULL
    WHERE id=job;
    INSERT INTO scholar.audit_logs(action,target_type,target_id,details)
    VALUES ('extraction.review_required','document_version',version_id,
            jsonb_build_object('job_id',job,'attempt',attempt,'page_count',expected,
                               'ocr_pages',(SELECT count(*) FROM jsonb_array_elements(pages) AS x(p)
                                            WHERE p->'used_ocr'='true'::jsonb)));
    RETURN true;
END;
$body$;
-- next
CREATE FUNCTION scholar.fail_extraction(job uuid,attempt integer,code text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE retry boolean; outcome text;
BEGIN
    IF code IS NULL OR code NOT IN ('invalid_pdf','no_text','ocr_unavailable','ocr_error',
       'parser_timeout','text_limit','render_limit','storage_error','worker_error','invalid_pages')
       THEN RAISE EXCEPTION 'Unknown error' USING ERRCODE='22023';
    END IF;
    retry := attempt<3 AND code IN ('storage_error','ocr_error','worker_error','parser_timeout');
    UPDATE scholar.ingestion_jobs j
       SET state=CASE WHEN retry THEN 'queued' ELSE 'failed' END,
           error_code=code,
           lease_until=CASE WHEN retry THEN clock_timestamp()+attempt*interval '30 seconds' END
     WHERE j.id=job AND j.state='running' AND j.attempts=attempt
       AND j.idempotency_key='extract:' || j.document_version_id::text
       AND j.lease_until>clock_timestamp()
    RETURNING state INTO outcome;
    RETURN outcome;
END;
$body$;
-- next
CREATE FUNCTION scholar.retry_extraction(job uuid)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE actor uuid;
BEGIN
    SELECT user_id INTO actor FROM scholar.user_roles WHERE user_id=(SELECT scholar.session_owner())
      AND role='admin' FOR SHARE;
    IF actor IS NULL THEN RAISE EXCEPTION 'Admin required' USING ERRCODE='42501'; END IF;
    UPDATE scholar.ingestion_jobs j SET state='queued',lease_until=NULL,error_code=NULL
      FROM scholar.document_versions d
     WHERE j.id=job AND j.state='failed' AND d.id=j.document_version_id
       AND j.idempotency_key='extract:' || d.id::text AND d.review_status='draft'
       AND d.publication_status='unpublished' AND EXISTS (
           SELECT 1 FROM scholar.upload_tickets t WHERE t.document_version_id=d.id)
       AND NOT EXISTS (SELECT 1 FROM scholar.document_pages p WHERE p.document_version_id=d.id);
    IF NOT FOUND THEN RETURN false; END IF;
    INSERT INTO scholar.audit_logs(actor_id,action,target_type,target_id)
    VALUES(actor,'extraction.retry','ingestion_job',job);
    RETURN true;
END;
$body$;
-- next
CREATE VIEW scholar.admin_extraction_jobs WITH (security_barrier=true) AS
SELECT j.id,j.document_version_id,j.state,j.attempts,j.error_code,j.lease_until,j.created_at,t.page_count
  FROM scholar.ingestion_jobs j
  JOIN scholar.upload_tickets t ON t.document_version_id=j.document_version_id
 WHERE (SELECT scholar.catalog_admin()) IS NOT NULL
   AND j.idempotency_key='extract:' || j.document_version_id::text;
-- next
CREATE VIEW scholar.admin_extracted_pages WITH (security_barrier=true) AS
SELECT p.document_version_id,p.page_number,p.raw_text,p.cleaned_text,p.used_ocr
  FROM scholar.document_pages p JOIN scholar.ingestion_jobs j
    ON j.document_version_id=p.document_version_id
 WHERE (SELECT scholar.catalog_admin()) IS NOT NULL
   AND j.idempotency_key='extract:' || j.document_version_id::text
   AND j.state IN ('review_required','indexing','completed');
