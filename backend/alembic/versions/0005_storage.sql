CREATE TABLE scholar.upload_tickets (
    sha256 VARCHAR(64) NOT NULL,
    metadata_digest BYTEA NOT NULL,
    byte_size INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    created_by UUID,
    document_version_id UUID,
    completed_at TIMESTAMP WITH TIME ZONE,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_upload_tickets PRIMARY KEY (id),
    CONSTRAINT ck_upload_tickets_digest CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_upload_tickets_size CHECK (byte_size BETWEEN 1 AND 6291456),
    CONSTRAINT ck_upload_tickets_pages CHECK (page_count BETWEEN 1 AND 500),
    CONSTRAINT ck_upload_tickets_completion CHECK ((document_version_id IS NULL) = (completed_at IS NULL)),
    CONSTRAINT uq_upload_tickets_sha256 UNIQUE (sha256),
    CONSTRAINT fk_upload_tickets_created_by FOREIGN KEY(created_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL,
    CONSTRAINT uq_upload_tickets_document_version_id UNIQUE (document_version_id),
    CONSTRAINT fk_upload_tickets_document_version_id FOREIGN KEY(document_version_id) REFERENCES scholar.document_versions (id)
);
-- next
ALTER TABLE scholar.upload_tickets ENABLE ROW LEVEL SECURITY;
-- next
REVOKE ALL ON scholar.upload_tickets FROM PUBLIC, anon, authenticated, service_role, scholar_api;
-- next
CREATE VIEW scholar.admin_uploads WITH (security_barrier=true) AS
SELECT t.id, t.byte_size, t.page_count, t.created_at, t.completed_at, t.document_version_id
FROM scholar.upload_tickets t WHERE (SELECT scholar.catalog_admin()) IS NOT NULL;
-- next
CREATE VIEW scholar.admin_documents WITH (security_barrier=true) AS
SELECT v.id, v.document_id, d.title, d.kind, v.revision, v.review_status, v.publication_status,
       v.created_at, t.byte_size, t.page_count, t.id AS ticket_id, t.sha256
FROM scholar.upload_tickets t
JOIN scholar.document_versions v ON v.id=t.document_version_id AND t.sha256=v.sha256
JOIN scholar.documents d ON d.id=v.document_id
WHERE (SELECT scholar.catalog_admin()) IS NOT NULL AND t.completed_at IS NOT NULL
  AND v.storage_key='pdf/' || t.id::text || '.pdf';
-- next
CREATE FUNCTION scholar.reserve_pdf(digest text, bytes_count integer, pages integer, meta jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    actor uuid;
    ticket scholar.upload_tickets%ROWTYPE;
    fingerprint bytea := sha256(convert_to(meta::text,'UTF8'));
BEGIN
    SELECT user_id INTO actor FROM scholar.user_roles
    WHERE user_id=(SELECT scholar.session_owner()) AND role='admin' FOR SHARE;
    IF actor IS NULL THEN
        RAISE EXCEPTION 'Admin required' USING ERRCODE='42501';
    END IF;
    IF meta IS NULL OR jsonb_typeof(meta)<>'object'
       OR coalesce(meta->>'kind','') NOT IN ('syllabus','exam','notes')
       OR length(btrim(coalesce(meta->>'title',''))) NOT BETWEEN 1 AND 240
       OR length(btrim(coalesce(meta->>'rights',''))) NOT BETWEEN 12 AND 1000
       OR meta - ARRAY['kind','title','rights','source_url','document_id'] <> '{}'::jsonb THEN
        RAISE EXCEPTION 'Invalid metadata' USING ERRCODE='22023';
    END IF;
    IF meta->>'document_id' IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM scholar.documents d WHERE d.id=(meta->>'document_id')::uuid
          AND d.title=meta->>'title' AND d.kind=meta->>'kind'
    ) THEN
        RAISE EXCEPTION 'Document mismatch' USING ERRCODE='23503';
    END IF;
    IF EXISTS (SELECT 1 FROM scholar.document_versions v WHERE v.sha256=digest) THEN
        RAISE EXCEPTION 'Duplicate' USING ERRCODE='23505';
    END IF;
    INSERT INTO scholar.upload_tickets(sha256,metadata_digest,byte_size,page_count,created_by)
      VALUES (digest,fingerprint,bytes_count,pages,actor) ON CONFLICT (sha256) DO NOTHING;
    SELECT * INTO STRICT ticket FROM scholar.upload_tickets t WHERE t.sha256=digest FOR UPDATE;
    IF ticket.document_version_id IS NOT NULL OR ticket.metadata_digest IS DISTINCT FROM fingerprint
       OR ticket.byte_size<>bytes_count OR ticket.page_count<>pages THEN
        RAISE EXCEPTION 'Duplicate or conflicting metadata' USING ERRCODE='23505';
    END IF;
    RETURN ticket.id;
END;
$body$;
-- next
CREATE FUNCTION scholar.complete_pdf(ticket_id uuid, meta jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    actor uuid;
    ticket scholar.upload_tickets%ROWTYPE;
    path text := 'pdf/' || ticket_id::text || '.pdf';
    doc uuid := (meta->>'document_id')::uuid;
    version_id uuid;
    next_revision integer;
BEGIN
    SELECT user_id INTO actor FROM scholar.user_roles
    WHERE user_id=(SELECT scholar.session_owner()) AND role='admin' FOR SHARE;
    IF actor IS NULL THEN
        RAISE EXCEPTION 'Admin required' USING ERRCODE='42501';
    END IF;
    SELECT * INTO ticket FROM scholar.upload_tickets t WHERE t.id=ticket_id FOR UPDATE;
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
    IF doc IS NULL THEN
        INSERT INTO scholar.documents(kind,title)
        VALUES(meta->>'kind',meta->>'title') RETURNING id INTO doc;
    ELSE
        PERFORM 1 FROM scholar.documents d WHERE d.id=doc AND d.kind=meta->>'kind'
          AND d.title=meta->>'title' FOR UPDATE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Unknown document' USING ERRCODE='23503'; END IF;
    END IF;
    SELECT coalesce(max(revision),0)+1 INTO next_revision
      FROM scholar.document_versions WHERE document_id=doc;
    INSERT INTO scholar.document_versions
        (document_id,revision,source_url,storage_key,sha256,rights,uploaded_by)
    VALUES(doc,next_revision,meta->>'source_url',path,ticket.sha256,meta->>'rights',actor)
    RETURNING id INTO version_id;
    UPDATE scholar.upload_tickets SET document_version_id=version_id,completed_at=clock_timestamp()
    WHERE id=ticket_id;
    INSERT INTO scholar.ingestion_jobs(document_version_id,idempotency_key)
    VALUES(version_id,'extract:' || version_id::text);
    INSERT INTO scholar.audit_logs(actor_id,action,target_type,target_id,details)
    VALUES(actor,'storage.uploaded','document_version',version_id,
           jsonb_build_object('revision',next_revision,'byte_size',ticket.byte_size));
    RETURN version_id;
END;
$body$;
