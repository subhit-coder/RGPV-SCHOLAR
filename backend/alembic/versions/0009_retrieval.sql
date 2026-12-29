CREATE FUNCTION scholar.retrieve_chunks(
    branch uuid,term integer,subject uuid,scope_id uuid,unit_filter uuid,topic_filter uuid,
    kind_filter text,k integer,query_vector jsonb,query_revision text,
    trace_id uuid,token_count integer,elapsed_ms integer
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE
    started timestamptz:=clock_timestamp();
    actor uuid:=scholar.session_owner();
    q extensions.vector;
    hits jsonb;
BEGIN
    IF actor IS NULL THEN RAISE EXCEPTION 'Session required' USING ERRCODE='42501'; END IF;
    IF coalesce(k,0) NOT BETWEEN 1 AND 12 OR coalesce(term,0) NOT BETWEEN 1 AND 8
       OR (topic_filter IS NOT NULL AND unit_filter IS NULL)
       OR kind_filter NOT IN ('syllabus','notes','exam')
       OR trace_id IS NULL OR coalesce(token_count,0) NOT BETWEEN 1 AND 512
       OR coalesce(elapsed_ms,-1) NOT BETWEEN 0 AND 3600000
       OR query_revision IS DISTINCT FROM '761b726dd34fb83930e26aab4e9ac3899aa1fa78-int8-mean-l2-v1'
       OR jsonb_typeof(query_vector) IS DISTINCT FROM 'array'
       OR jsonb_array_length(query_vector)<>384 THEN
        RAISE EXCEPTION 'Invalid search' USING ERRCODE='22023';
    END IF;
    q:=query_vector::text::extensions.vector;
    IF abs(extensions.vector_norm(q)-1.0)>0.0001 THEN
        RAISE EXCEPTION 'Invalid vector' USING ERRCODE='22023';
    END IF;

    -- Visibility, scope and ranking share a statement snapshot, including after inference.
    WITH visible AS MATERIALIZED (
        SELECT DISTINCT v.id,v.document_version_id
        FROM scholar.catalog_outline v
        JOIN scholar.document_versions parent ON parent.id=v.document_version_id
        WHERE v.id=scope_id AND v.branch_id=branch AND v.semester=term AND v.subject_id=subject
          AND (unit_filter IS NULL OR unit_filter=v.unit_id)
          AND (topic_filter IS NULL OR topic_filter=v.topic_id)
          AND EXISTS (SELECT 1 FROM scholar.review_events a
                      JOIN scholar.user_roles r ON r.user_id=a.actor_id
                      WHERE a.document_version_id=parent.id AND a.action='approve'
                        AND a.actor_id=parent.reviewed_by AND a.evidence_reference IS NOT NULL
                        AND r.role IN ('reviewer','admin'))
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=parent.id
                      AND a.action='publish' AND a.syllabus_version_id=v.id)
    ), eligible AS MATERIALIZED (
        SELECT p.job_id,p.generation,p.model_id,p.sections,d.title,d.kind,v.id AS doc,v.revision
        FROM visible s
        JOIN scholar.index_plans p ON p.syllabus_version_id=s.id
        JOIN scholar.ingestion_jobs j ON j.id=p.job_id AND j.state='completed'
        JOIN scholar.embedding_models m ON m.id=p.model_id
        JOIN scholar.document_versions v ON v.id=j.document_version_id
        JOIN scholar.documents d ON d.id=v.document_id
        WHERE j.idempotency_key='index:'||v.id::text||':'||s.id::text
          AND m.provider='onnx-cpu' AND m.model_name='Xenova/multilingual-e5-small'
          AND m.revision=query_revision AND m.dimensions=384
          AND (kind_filter IS NULL OR d.kind=kind_filter)
          AND v.publication_status='published' AND v.published_at<=now()
          AND v.review_status='approved' AND v.reviewed_at<=now()
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=v.id
                      AND a.action='publish' AND a.syllabus_version_id=s.id)
          AND (d.kind<>'exam' OR EXISTS (
              SELECT 1 FROM scholar.exam_papers paper WHERE paper.document_version_id=v.id
                AND paper.subject_id=subject AND paper.review_status='approved'
                AND paper.reviewed_by=v.reviewed_by AND paper.reviewed_at<=now()))
          AND p.signature=scholar.index_signature(v.id,s.id,p.sections)
    ), candidates AS MATERIALIZED (
        SELECT c.id AS chunk_id,c.ordinal,c.body,c.document_version_id,c.syllabus_version_id,
               p.revision AS document_revision,p.title,p.kind,c.unit_id,u.number AS unit_number,
               c.topic_id,c.page_from AS page_number,h.start_char,h.end_char,e.embedding
        FROM eligible p
        CROSS JOIN LATERAL scholar.index_sections(p.doc,p.sections) x
        JOIN scholar.chunk_spans h ON h.job_id=p.job_id AND h.generation=p.generation
          AND h.section_number=x.section_number
        JOIN scholar.document_chunks c ON c.id=h.chunk_id AND c.document_version_id=p.doc
          AND c.syllabus_version_id=scope_id AND c.unit_id=x.unit_id
          AND c.topic_id IS NOT DISTINCT FROM x.topic_id
        JOIN scholar.units u ON u.id=c.unit_id AND u.syllabus_version_id=scope_id
        JOIN scholar.embeddings e ON e.chunk_id=c.id AND e.model_id=p.model_id AND e.dimensions=384
        WHERE (unit_filter IS NULL OR c.unit_id=unit_filter)
          AND (topic_filter IS NULL OR c.topic_id=topic_filter)
          AND c.page_from=x.page_number AND c.page_to=x.page_number
          AND h.start_char>=x.start_char AND h.end_char<=x.end_char
          AND c.body=substr(x.body,h.start_char-x.start_char+1,h.end_char-h.start_char)
          AND abs(extensions.vector_norm(e.embedding)-1.0)<=0.0001
    ), scored AS MATERIALIZED (
        SELECT chunk_id,ordinal,body,document_version_id,syllabus_version_id,document_revision,
               title,kind,unit_id,unit_number,topic_id,page_number,start_char,end_char,
               1.0-(embedding OPERATOR(extensions.<=>) q) AS score
        FROM candidates
    ), best AS (
        SELECT DISTINCT ON (body) * FROM scored
        WHERE score>=0.80 AND score>=(SELECT max(score) FROM scored)-0.025
        ORDER BY body,score DESC,document_version_id,ordinal,chunk_id
    ), ranked AS (
        SELECT * FROM best ORDER BY score DESC,document_version_id,ordinal,chunk_id LIMIT k
    )
    SELECT CASE WHEN EXISTS (SELECT 1 FROM visible) THEN
        coalesce(jsonb_agg(to_jsonb(r)-'ordinal' ORDER BY score DESC,document_version_id,
                           ordinal,chunk_id),'[]'::jsonb) END INTO hits
    FROM ranked r;
    IF hits IS NULL THEN RETURN NULL; END IF;
    INSERT INTO scholar.usage_logs(request_id,user_id,route,provider_model,latency_ms,
                                   tokens_in,tokens_out,estimated_usd,status)
    VALUES(trace_id,actor,'retrieval','Xenova/multilingual-e5-small',
           elapsed_ms+floor(extract(epoch FROM clock_timestamp()-started)*1000)::integer,
           token_count,0,0,CASE WHEN hits='[]'::jsonb THEN 'insufficient_evidence' ELSE 'matched' END);
    RETURN hits;
END;
$body$;
