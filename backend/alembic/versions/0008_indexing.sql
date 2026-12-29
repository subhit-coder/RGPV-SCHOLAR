CREATE TABLE scholar.index_plans (
    job_id UUID NOT NULL,
    syllabus_version_id UUID NOT NULL,
    model_id UUID NOT NULL,
    requested_by UUID,
    generation UUID DEFAULT gen_random_uuid() NOT NULL,
    base_attempt INTEGER DEFAULT '0' NOT NULL,
    signature TEXT NOT NULL,
    sections JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_index_plans PRIMARY KEY (job_id),
    CONSTRAINT ck_index_plans_attempt CHECK (base_attempt >= 0),
    CONSTRAINT ck_index_plans_sections CHECK (jsonb_typeof(sections) = 'array' AND jsonb_array_length(sections) BETWEEN 1 AND 500),
    CONSTRAINT fk_index_plans_job_id FOREIGN KEY(job_id) REFERENCES scholar.ingestion_jobs (id),
    CONSTRAINT fk_index_plans_syllabus_version_id FOREIGN KEY(syllabus_version_id) REFERENCES scholar.syllabus_versions (id),
    CONSTRAINT fk_index_plans_model_id FOREIGN KEY(model_id) REFERENCES scholar.embedding_models (id),
    CONSTRAINT fk_index_plans_requested_by FOREIGN KEY(requested_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_index_scope ON scholar.index_plans (syllabus_version_id, model_id);
-- next
ALTER TABLE scholar.index_plans ENABLE ROW LEVEL SECURITY;
-- next
REVOKE ALL ON scholar.index_plans FROM PUBLIC,anon,authenticated,service_role,scholar_api,scholar_worker;
-- next
CREATE TABLE scholar.chunk_spans (
    chunk_id UUID NOT NULL,
    job_id UUID NOT NULL,
    generation UUID NOT NULL,
    section_number INTEGER NOT NULL,
    start_char INTEGER NOT NULL,
    end_char INTEGER NOT NULL,
    tokens INTEGER NOT NULL,
    CONSTRAINT pk_chunk_spans PRIMARY KEY (chunk_id),
    CONSTRAINT ck_chunk_spans_range CHECK (section_number >= 0 AND start_char >= 0 AND end_char > start_char),
    CONSTRAINT ck_chunk_spans_tokens CHECK (tokens BETWEEN 1 AND 512),
    CONSTRAINT fk_chunk_spans_chunk_id FOREIGN KEY(chunk_id) REFERENCES scholar.document_chunks (id) ON DELETE CASCADE,
    CONSTRAINT fk_chunk_spans_job_id FOREIGN KEY(job_id) REFERENCES scholar.index_plans (job_id)
);
-- next
CREATE INDEX ix_chunk_spans_job_id ON scholar.chunk_spans (job_id);
-- next
ALTER TABLE scholar.chunk_spans ENABLE ROW LEVEL SECURITY;
-- next
REVOKE ALL ON scholar.chunk_spans FROM PUBLIC,anon,authenticated,service_role,scholar_api,scholar_worker;
-- next
-- Derive text only from the selected page and its latest human decision.
CREATE FUNCTION scholar.index_sections(doc uuid,parts jsonb)
RETURNS TABLE(section_number integer,page_number integer,start_char integer,end_char integer,
              unit_id uuid,topic_id uuid,body text)
LANGUAGE sql STABLE SECURITY INVOKER SET search_path=''
AS $body$
    SELECT (x.n-1)::integer,p.page_number,(s->>'start_char')::integer,(s->>'end_char')::integer,
           (s->>'unit_id')::uuid,(s->>'topic_id')::uuid,
           substr(coalesce(r.corrected_text,p.cleaned_text,p.raw_text),
                  (s->>'start_char')::integer+1,(s->>'end_char')::integer-(s->>'start_char')::integer)
    FROM jsonb_array_elements(parts) WITH ORDINALITY x(s,n)
    JOIN scholar.document_pages p ON p.document_version_id=doc
        AND p.page_number=(s->>'page_number')::integer
    JOIN LATERAL (
        SELECT e.corrected_text,e.actor_id FROM scholar.review_events e
        WHERE e.document_version_id=doc AND e.page_number=p.page_number
        ORDER BY e.id DESC LIMIT 1
    ) r ON r.actor_id IS NOT NULL
$body$;
-- next
CREATE FUNCTION scholar.index_signature(doc uuid,scope_id uuid,parts jsonb)
RETURNS text LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
AS $body$
DECLARE kind_name text; approval bigint; fingerprint text;
BEGIN
    SELECT d.kind,a.id INTO kind_name,approval
    FROM scholar.document_versions v JOIN scholar.documents d ON d.id=v.document_id
    JOIN scholar.review_events a ON a.document_version_id=v.id AND a.action='approve'
       AND a.actor_id=v.reviewed_by AND a.evidence_reference IS NOT NULL
    JOIN scholar.syllabus_versions s ON s.id=scope_id
    JOIN scholar.document_versions parent ON parent.id=s.document_version_id
    WHERE v.id=doc AND v.review_status='approved' AND v.reviewed_at<=now()
      AND v.publication_status IN ('unpublished','published')
      AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=v.reviewed_by
                  AND r.role IN ('admin','reviewer'))
      AND parent.review_status='approved' AND parent.reviewed_by IS NOT NULL
      AND parent.publication_status IN ('unpublished','published')
      AND ((d.kind='syllabus' AND s.document_version_id=doc AND s.status IN ('draft','published'))
       OR (d.kind IN ('notes','exam') AND a.syllabus_version_id=scope_id
           AND s.status='published' AND parent.publication_status='published'
           AND (s.effective_from IS NULL OR s.effective_from<=CURRENT_DATE)));
    IF NOT FOUND THEN RETURN NULL; END IF;
    WITH spans AS (
        SELECT x.*,lag(page_number) OVER (ORDER BY section_number) AS prev_page,
               lag(end_char) OVER (ORDER BY section_number) AS prev_end
        FROM scholar.index_sections(doc,parts) x
    )
    SELECT encode(sha256(convert_to(jsonb_build_array(approval,parts,
           jsonb_agg(jsonb_build_array(u.number,u.title,t.position,t.title,x.body)
                     ORDER BY x.section_number))::text,'UTF8')),'hex') INTO fingerprint
    FROM spans x
    JOIN scholar.units u ON u.id=x.unit_id AND u.syllabus_version_id=scope_id
    LEFT JOIN scholar.topics t ON t.id=x.topic_id AND t.unit_id=u.id
    WHERE x.start_char>=0 AND x.end_char>x.start_char AND x.end_char<=200000
       AND length(x.body)=x.end_char-x.start_char AND length(btrim(x.body,E' \t\r\n'))>0
       AND (x.topic_id IS NULL OR t.id IS NOT NULL)
       AND (x.prev_page IS NULL OR x.page_number>x.prev_page
            OR (x.page_number=x.prev_page AND x.start_char>=x.prev_end))
       AND (kind_name<>'exam' OR EXISTS (
          SELECT 1 FROM scholar.exam_questions q JOIN scholar.question_unit_mappings m
          ON m.question_id=q.id WHERE q.paper_id=doc AND q.page_number=x.page_number
           AND q.review_status='approved' AND q.reviewed_by IS NOT NULL AND q.approved_text=x.body
           AND m.review_status='approved' AND m.reviewed_by IS NOT NULL AND m.unit_id=u.id))
    HAVING count(*)=jsonb_array_length(parts) AND sum(length(x.body)) BETWEEN 1 AND 300000;
    RETURN fingerprint;
END;
$body$;
-- next
CREATE VIEW scholar.admin_index_jobs WITH (security_barrier=true) AS
SELECT j.id,j.document_version_id,p.syllabus_version_id,j.state,j.error_code,j.lease_until,
       j.attempts-p.base_attempt AS attempts,p.generation,p.model_id,m.provider,m.model_name,
       m.revision AS model_revision,m.dimensions,p.sections,p.created_at,
       (SELECT count(*) FROM scholar.chunk_spans c WHERE c.job_id=p.job_id
        AND c.generation=p.generation) AS chunk_count
FROM scholar.index_plans p JOIN scholar.ingestion_jobs j ON j.id=p.job_id
JOIN scholar.embedding_models m ON m.id=p.model_id
WHERE (SELECT scholar.catalog_admin()) IS NOT NULL;
-- next
CREATE VIEW scholar.admin_index_chunks WITH (security_barrier=true) AS
SELECT c.id,c.ordinal,c.document_version_id,c.syllabus_version_id,c.unit_id,c.topic_id,
       c.page_from AS page_number,c.body,h.start_char,h.end_char,h.tokens,h.job_id,h.section_number
FROM scholar.chunk_spans h JOIN scholar.document_chunks c ON c.id=h.chunk_id
JOIN scholar.index_plans p ON p.job_id=h.job_id AND p.generation=h.generation
JOIN scholar.ingestion_jobs j ON j.id=h.job_id AND j.state='completed'
WHERE (SELECT scholar.catalog_admin()) IS NOT NULL;
-- next
CREATE FUNCTION scholar.request_index(doc uuid,scope_id uuid,expected bigint,preview text,
                                     parts jsonb,replace_generation uuid)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE actor uuid; request_key text; fingerprint text; model uuid; work_id uuid; old record;
BEGIN
    SELECT user_id INTO actor FROM scholar.user_roles
    WHERE user_id=(SELECT scholar.session_owner()) AND role='admin' FOR SHARE;
    IF actor IS NULL THEN RAISE EXCEPTION 'Admin required' USING ERRCODE='42501'; END IF;
    IF jsonb_typeof(parts) IS DISTINCT FROM 'array' OR jsonb_array_length(parts) NOT BETWEEN 1 AND 500
       OR EXISTS (SELECT 1 FROM jsonb_array_elements(parts) x
                  WHERE jsonb_typeof(x)<>'object' OR x-ARRAY['page_number','start_char','end_char',
                        'unit_id','topic_id']<>'{}'::jsonb
                     OR coalesce((x->>'start_char')::integer,-1)<0
                     OR coalesce((x->>'end_char')::integer,0) NOT BETWEEN 1 AND 200000
                     OR (x->>'end_char')::integer<=(x->>'start_char')::integer)
       OR (SELECT sum((x->>'end_char')::integer-(x->>'start_char')::integer)
             FROM jsonb_array_elements(parts) x)>300000 THEN
        RAISE EXCEPTION 'Invalid selections' USING ERRCODE='22023';
    END IF;
    PERFORM pg_advisory_xact_lock(7246198302);
    PERFORM 1 FROM scholar.syllabus_versions WHERE id=scope_id FOR SHARE;
    IF NOT EXISTS (SELECT 1 FROM scholar.admin_publication_preview v
                   WHERE v.id=scope_id AND v.complete AND v.outline_token=preview)
       OR NOT EXISTS (SELECT 1 FROM scholar.review_documents d
                      WHERE d.id=doc AND d.review_revision=expected) THEN
        RAISE EXCEPTION 'Stale selection' USING ERRCODE='P0001';
    END IF;
    fingerprint:=scholar.index_signature(doc,scope_id,parts);
    IF fingerprint IS NULL THEN RAISE EXCEPTION 'Ineligible source' USING ERRCODE='P0001'; END IF;
    INSERT INTO scholar.embedding_models(provider,model_name,revision,dimensions)
    VALUES('onnx-cpu','Xenova/multilingual-e5-small',
           '761b726dd34fb83930e26aab4e9ac3899aa1fa78-int8-mean-l2-v1',384)
    ON CONFLICT DO NOTHING;
    SELECT id INTO STRICT model FROM scholar.embedding_models
    WHERE provider='onnx-cpu' AND model_name='Xenova/multilingual-e5-small' AND dimensions=384
      AND revision='761b726dd34fb83930e26aab4e9ac3899aa1fa78-int8-mean-l2-v1';
    request_key:='index:' || doc::text || ':' || scope_id::text;
    SELECT j.id,j.state,j.attempts,p.generation,p.model_id,p.signature INTO old
    FROM scholar.ingestion_jobs j JOIN scholar.index_plans p ON p.job_id=j.id
    WHERE j.idempotency_key=request_key FOR UPDATE OF j,p;
    IF FOUND THEN
        IF replace_generation IS NULL AND old.signature=fingerprint AND old.model_id=model THEN
            RETURN old.id;
        END IF;
        IF old.generation IS DISTINCT FROM replace_generation OR old.state NOT IN ('completed','failed') THEN
            RAISE EXCEPTION 'Check generation' USING ERRCODE='P0001';
        END IF;
        work_id:=old.id;
        UPDATE scholar.index_plans SET generation=gen_random_uuid(),base_attempt=old.attempts,
            sections=parts,model_id=model,signature=fingerprint,requested_by=actor,created_at=now()
        WHERE job_id=work_id;
        UPDATE scholar.ingestion_jobs SET state='queued',error_code=NULL,lease_until=NULL WHERE id=work_id;
    ELSE
        IF replace_generation IS NOT NULL THEN RAISE EXCEPTION 'Missing job' USING ERRCODE='P0001'; END IF;
        INSERT INTO scholar.ingestion_jobs(document_version_id,idempotency_key)
        VALUES(doc,request_key) RETURNING id INTO work_id;
        INSERT INTO scholar.index_plans(job_id,syllabus_version_id,model_id,sections,signature,requested_by)
        VALUES(work_id,scope_id,model,parts,fingerprint,actor);
    END IF;
    INSERT INTO scholar.audit_logs(actor_id,action,target_type,target_id,details)
    VALUES(actor,'index.queued','ingestion_job',work_id,jsonb_build_object('document',doc,
            'scope',scope_id,'selections',jsonb_array_length(parts),'model',model));
    RETURN work_id;
END;
$body$;
-- next
CREATE FUNCTION scholar.claim_index(only_job uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE item record; payload jsonb;
BEGIN
    SELECT j.id,j.document_version_id,j.attempts,p.sections,p.generation,p.base_attempt,
           p.signature,p.syllabus_version_id,m.provider,m.model_name,m.revision,m.dimensions
    INTO item FROM scholar.ingestion_jobs j JOIN scholar.index_plans p ON p.job_id=j.id
    JOIN scholar.embedding_models m ON m.id=p.model_id
    WHERE (only_job IS NULL OR j.id=only_job) AND j.state IN ('queued','indexing')
      AND (j.lease_until IS NULL OR j.lease_until<=clock_timestamp())
    ORDER BY p.created_at,j.id LIMIT 1 FOR UPDATE OF j SKIP LOCKED;
    IF NOT FOUND THEN RETURN NULL; END IF;
    IF item.attempts-item.base_attempt>=3 OR item.signature IS DISTINCT FROM
        scholar.index_signature(item.document_version_id,item.syllabus_version_id,item.sections) THEN
        UPDATE scholar.ingestion_jobs SET state='failed',lease_until=NULL,
           error_code=CASE WHEN item.attempts-item.base_attempt>=3 THEN 'lease_expired'
                           ELSE 'source_changed' END WHERE id=item.id;
        RETURN jsonb_build_object('failed',true);
    END IF;
    SELECT jsonb_agg(to_jsonb(x) ORDER BY x.section_number) INTO payload
    FROM scholar.index_sections(item.document_version_id,item.sections) x;
    UPDATE scholar.ingestion_jobs SET state='indexing',attempts=attempts+1,error_code=NULL,
           lease_until=clock_timestamp()+interval '10 minutes' WHERE id=item.id;
    RETURN jsonb_build_object('job_id',item.id,'generation',item.generation,
        'attempt',item.attempts+1,'provider',item.provider,'model_name',item.model_name,
        'revision',item.revision,'dimensions',item.dimensions,'sections',payload);
END;
$body$;
-- next
CREATE FUNCTION scholar.fail_index(work_id uuid,attempt integer,code text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE outcome text;
BEGIN
    IF code IS NULL OR code NOT IN ('model_mismatch','invalid_output','worker_error','input_limit',
                                    'inference_timeout','source_changed') THEN
        RAISE EXCEPTION 'Invalid error' USING ERRCODE='22023';
    END IF;
    UPDATE scholar.ingestion_jobs j SET error_code=code,
       state=CASE WHEN attempt-p.base_attempt<3 AND code IN ('worker_error','inference_timeout')
                  THEN 'queued' ELSE 'failed' END,
       lease_until=CASE WHEN attempt-p.base_attempt<3 AND code IN ('worker_error','inference_timeout')
                  THEN clock_timestamp()+(attempt-p.base_attempt)*interval '30 seconds' END
    FROM scholar.index_plans p WHERE j.id=work_id AND p.job_id=j.id AND j.state='indexing'
        AND j.attempts=attempt AND j.lease_until>clock_timestamp()
    RETURNING j.state INTO outcome;
    RETURN outcome;
END;
$body$;
-- next
CREATE FUNCTION scholar.save_index(work_id uuid,attempt integer,batch jsonb,elapsed integer)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE item record; section record; part jsonb; vec extensions.vector; chunk uuid;
        first_pos integer; last_pos integer; prev_end integer; total integer:=0;
        num integer:=0; size integer; used integer;
BEGIN
    PERFORM pg_advisory_xact_lock(7246198302);
    SELECT j.document_version_id,p.*,m.dimensions,m.model_name INTO item
    FROM scholar.ingestion_jobs j JOIN scholar.index_plans p ON p.job_id=j.id
    JOIN scholar.embedding_models m ON m.id=p.model_id
    WHERE j.id=work_id AND j.state='indexing' AND j.attempts=attempt
      AND j.lease_until>clock_timestamp() FOR UPDATE OF j,p;
    IF NOT FOUND THEN RETURN 'stale'; END IF;
    PERFORM 1 FROM scholar.syllabus_versions WHERE id=item.syllabus_version_id FOR SHARE;
    IF item.signature IS DISTINCT FROM scholar.index_signature(
              item.document_version_id,item.syllabus_version_id,item.sections) THEN
        RETURN scholar.fail_index(work_id,attempt,'source_changed');
    END IF;
    IF jsonb_typeof(batch) IS DISTINCT FROM 'array' OR jsonb_array_length(batch) NOT BETWEEN 1 AND 512
        OR elapsed IS NULL OR elapsed NOT BETWEEN 0 AND 600000 THEN
        RAISE EXCEPTION 'Invalid batch' USING ERRCODE='22023';
    END IF;
    size:=jsonb_array_length(batch);
    -- Only replace the rows owned by this job. Any failure rolls back the complete change.
    DELETE FROM scholar.document_chunks c USING scholar.chunk_spans h
    WHERE h.job_id=work_id AND h.chunk_id=c.id AND c.document_version_id=item.document_version_id
       AND c.syllabus_version_id=item.syllabus_version_id;
    FOR section IN SELECT * FROM scholar.index_sections(item.document_version_id,item.sections)
                   ORDER BY section_number LOOP
        prev_end:=section.start_char;
        WHILE prev_end<section.end_char LOOP
            part:=batch->num;
            first_pos:=(part->>'start_char')::integer;
            last_pos:=(part->>'end_char')::integer;
            used:=(part->>'tokens')::integer;
            IF num>=size OR (part->>'section_number')::integer IS DISTINCT FROM section.section_number
               OR first_pos IS NULL OR last_pos IS NULL OR first_pos<section.start_char
               OR first_pos>prev_end OR last_pos<=prev_end OR last_pos>section.end_char
               OR last_pos-first_pos>3000 OR used IS NULL OR used NOT BETWEEN 1 AND 512
               OR jsonb_typeof(part->'vector') IS DISTINCT FROM 'array'
               OR jsonb_array_length(part->'vector')<>item.dimensions THEN
                RAISE EXCEPTION 'Invalid span' USING ERRCODE='22023';
            END IF;
            vec:=(part->>'vector')::extensions.vector;
            IF abs(extensions.vector_norm(vec)-1.0)>0.0001 THEN
                RAISE EXCEPTION 'Invalid norm' USING ERRCODE='22023';
            END IF;
            INSERT INTO scholar.document_chunks(document_version_id,syllabus_version_id,
                   unit_id,topic_id,ordinal,body,page_from,page_to)
            VALUES(item.document_version_id,item.syllabus_version_id,section.unit_id,
                   section.topic_id,num,substr(section.body,first_pos-section.start_char+1,
                   last_pos-first_pos),section.page_number,section.page_number)
            RETURNING id INTO chunk;
            INSERT INTO scholar.chunk_spans(chunk_id,job_id,generation,section_number,
                                           start_char,end_char,tokens)
            VALUES(chunk,work_id,item.generation,section.section_number,first_pos,last_pos,used);
            INSERT INTO scholar.embeddings(chunk_id,model_id,dimensions,embedding)
            VALUES(chunk,item.model_id,item.dimensions,vec);
            prev_end:=last_pos;
            total:=total+used;
            num:=num+1;
        END LOOP;
    END LOOP;
    IF num<>size OR total>160000 THEN
        RAISE EXCEPTION 'Extra or oversized batch' USING ERRCODE='22023';
    END IF;
    UPDATE scholar.ingestion_jobs SET state='completed',lease_until=NULL,error_code=NULL
    WHERE id=work_id;
    INSERT INTO scholar.usage_logs(request_id,user_id,route,provider_model,latency_ms,tokens_in,
                                    estimated_usd,status)
    VALUES(item.generation,item.requested_by,'index',item.model_name,elapsed,total,0,'completed');
    INSERT INTO scholar.audit_logs(action,target_type,target_id,details)
    VALUES('index.completed','ingestion_job',work_id,jsonb_build_object('generation',item.generation,
           'chunks',num,'attempt',attempt,'model',item.model_id,'tokens',total));
    RETURN 'completed';
END;
$body$;
