CREATE TABLE scholar.upload_authorization (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    user_id uuid NOT NULL UNIQUE REFERENCES scholar.profiles(id) ON DELETE CASCADE,
    email text NOT NULL CHECK (email=lower(btrim(email)) AND email<>'')
);
-- next
ALTER TABLE scholar.upload_authorization ENABLE ROW LEVEL SECURITY;
-- next
REVOKE ALL ON scholar.upload_authorization FROM PUBLIC, anon, authenticated, service_role, scholar_worker, scholar_api;
-- next
CREATE FUNCTION scholar.upload_owner()
RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $body$
  SELECT b.user_id FROM scholar.upload_authorization b
  JOIN auth.users u ON u.id=b.user_id
  WHERE b.user_id=(SELECT scholar.session_owner())
    AND lower(u.email)=b.email AND u.email_confirmed_at IS NOT NULL
    AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=b.user_id AND r.role='uploader')
    AND NOT EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=b.user_id AND r.role IN ('admin','reviewer'))
$body$;
-- next
REVOKE ALL ON FUNCTION scholar.upload_owner() FROM PUBLIC, anon, authenticated, service_role, scholar_worker, scholar_api;
-- next
GRANT EXECUTE ON FUNCTION scholar.upload_owner() TO scholar_api;
-- next
CREATE VIEW scholar.upload_receipts WITH (security_barrier=true) AS
SELECT v.id, v.document_id, d.title, d.kind, v.revision, v.review_status, v.publication_status,
       v.created_at, t.byte_size, t.page_count
FROM scholar.upload_tickets t
JOIN scholar.document_versions v ON v.id=t.document_version_id AND t.sha256=v.sha256
JOIN scholar.documents d ON d.id=v.document_id
WHERE t.completed_at IS NOT NULL AND v.storage_key='pdf/' || t.id::text || '.pdf'
AND t.created_by=(SELECT scholar.upload_owner()) AND v.uploaded_by=t.created_by;
-- next
CREATE OR REPLACE FUNCTION scholar.reserve_pdf(digest text, bytes_count integer, pages integer, meta jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    actor uuid;
    ticket scholar.upload_tickets%ROWTYPE;
    fingerprint bytea := sha256(convert_to(meta::text,'UTF8'));
BEGIN
    SELECT b.user_id INTO actor
    FROM scholar.upload_authorization b JOIN scholar.user_roles r ON r.user_id=b.user_id
    WHERE b.user_id=(SELECT scholar.upload_owner()) AND r.role='uploader'
    FOR SHARE OF b,r;
    IF actor IS NULL OR meta->>'document_id' IS NOT NULL THEN
        RAISE EXCEPTION 'Document intake not allowed' USING ERRCODE='42501';
    END IF;
    IF meta IS NULL OR jsonb_typeof(meta)<>'object'
       OR coalesce(meta->>'kind','') NOT IN ('syllabus','exam','notes')
       OR length(btrim(coalesce(meta->>'title',''))) NOT BETWEEN 1 AND 240
       OR length(btrim(coalesce(meta->>'rights',''))) NOT BETWEEN 12 AND 1000
       OR meta - ARRAY['kind','title','rights','source_url','document_id'] <> '{}'::jsonb THEN
        RAISE EXCEPTION 'Invalid metadata' USING ERRCODE='22023';
    END IF;
    IF EXISTS (SELECT 1 FROM scholar.document_versions v WHERE v.sha256=digest) THEN
        RAISE EXCEPTION 'Duplicate' USING ERRCODE='23505';
    END IF;
    INSERT INTO scholar.upload_tickets(sha256,metadata_digest,byte_size,page_count,created_by)
      VALUES (digest,fingerprint,bytes_count,pages,actor) ON CONFLICT (sha256) DO NOTHING;
    SELECT * INTO STRICT ticket FROM scholar.upload_tickets t WHERE t.sha256=digest FOR UPDATE;
    IF ticket.created_by IS DISTINCT FROM actor THEN
        RAISE EXCEPTION 'Document intake not allowed' USING ERRCODE='42501';
    END IF;
    IF ticket.document_version_id IS NOT NULL OR ticket.metadata_digest IS DISTINCT FROM fingerprint
       OR ticket.byte_size<>bytes_count OR ticket.page_count<>pages THEN
        RAISE EXCEPTION 'Duplicate or conflicting metadata' USING ERRCODE='23505';
    END IF;
    RETURN ticket.id;
END;
$body$;
-- next
CREATE OR REPLACE FUNCTION scholar.complete_pdf(ticket_id uuid, meta jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    actor uuid;
    ticket scholar.upload_tickets%ROWTYPE;
    path text := 'pdf/' || ticket_id::text || '.pdf';
    doc uuid;
    version_id uuid;
BEGIN
    SELECT b.user_id INTO actor
    FROM scholar.upload_authorization b JOIN scholar.user_roles r ON r.user_id=b.user_id
    WHERE b.user_id=(SELECT scholar.upload_owner()) AND r.role='uploader'
    FOR SHARE OF b,r;
    IF actor IS NULL OR meta->>'document_id' IS NOT NULL THEN
        RAISE EXCEPTION 'Document intake not allowed' USING ERRCODE='42501';
    END IF;
    SELECT * INTO ticket FROM scholar.upload_tickets t WHERE t.id=ticket_id FOR UPDATE;
    IF ticket.created_by IS DISTINCT FROM actor THEN
        RAISE EXCEPTION 'Document intake not allowed' USING ERRCODE='42501';
    END IF;
    IF NOT FOUND OR ticket.metadata_digest IS DISTINCT FROM sha256(convert_to(meta::text,'UTF8')) THEN
        RAISE EXCEPTION 'Conflicting upload' USING ERRCODE='P0001';
    END IF;
    IF ticket.document_version_id IS NOT NULL THEN
        RAISE EXCEPTION 'Duplicate' USING ERRCODE='23505';
    END IF;
    -- The Storage API owns these tables. Only inspect the service's recorded object metadata.
    IF NOT EXISTS (
        SELECT 1 FROM storage.objects o JOIN storage.buckets b ON b.id=o.bucket_id
        WHERE b.id='scholar-academic' AND b.public IS FALSE AND o.name=path
          AND o.metadata->>'size'=ticket.byte_size::text
          AND o.metadata->>'mimetype'='application/pdf'
    ) THEN
        RAISE EXCEPTION 'Storage object not verified' USING ERRCODE='P0001';
    END IF;
    INSERT INTO scholar.documents(kind,title)
    VALUES(meta->>'kind',meta->>'title') RETURNING id INTO doc;
    INSERT INTO scholar.document_versions
        (document_id,revision,source_url,storage_key,sha256,rights,uploaded_by)
    VALUES(doc,1,meta->>'source_url',path,ticket.sha256,meta->>'rights',actor)
    RETURNING id INTO version_id;
    UPDATE scholar.upload_tickets SET document_version_id=version_id,completed_at=clock_timestamp()
    WHERE id=ticket_id;
    INSERT INTO scholar.ingestion_jobs(document_version_id,idempotency_key)
    VALUES(version_id,'extract:' || version_id::text);
    INSERT INTO scholar.audit_logs(actor_id,action,target_type,target_id,details)
    VALUES(actor,'storage.uploaded','document_version',version_id,
           jsonb_build_object('revision',1,'byte_size',ticket.byte_size));
    RETURN version_id;
END;
$body$;
