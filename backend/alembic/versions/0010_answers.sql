CREATE FUNCTION scholar.finish_answer(
    answer_id uuid,search_id uuid,branch uuid,term integer,subject uuid,scope_id uuid,
    unit_filter uuid,topic_filter uuid,kind_filter text,refs jsonb,model_name_in text,
    outcome text,input_count integer,output_count integer,elapsed_ms integer
) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE
    actor uuid:=scholar.session_owner();
    allowed boolean;
BEGIN
    IF actor IS NULL OR NOT EXISTS (
        SELECT 1 FROM scholar.usage_logs l
        WHERE l.user_id=actor AND l.request_id=search_id AND l.route='retrieval'
          AND (outcome<>'answered' OR l.status='matched')
    ) THEN RAISE EXCEPTION 'Invalid search session' USING ERRCODE='42501'; END IF;
    IF answer_id IS NULL OR coalesce(term,0) NOT BETWEEN 1 AND 8
       OR (topic_filter IS NOT NULL AND unit_filter IS NULL)
       OR kind_filter NOT IN ('syllabus','notes','exam')
       OR model_name_in IS DISTINCT FROM 'Qwen3-0.6B-ONNX-OPT-q4'
       OR coalesce(outcome,'') NOT IN ('answered','insufficient_evidence','invalid_output',
                                       'unavailable','timeout','input_limit')
       OR coalesce(input_count,-1) NOT BETWEEN 0 AND 2048
       OR coalesce(output_count,-1) NOT BETWEEN 0 AND 192
       OR coalesce(elapsed_ms,-1) NOT BETWEEN 0 AND 3600000
       OR jsonb_typeof(refs) IS DISTINCT FROM 'array' OR jsonb_array_length(refs)>5
       OR (outcome='answered' AND (jsonb_array_length(refs)=0 OR input_count=0 OR output_count=0))
    THEN RAISE EXCEPTION 'Invalid answer accounting' USING ERRCODE='22023'; END IF;

    -- Recheck every passage sent to the model, including uncited context.
    WITH visible AS MATERIALIZED (
        SELECT DISTINCT v.id FROM scholar.catalog_outline v
        JOIN scholar.document_versions parent ON parent.id=v.document_version_id
        WHERE v.id=scope_id AND v.branch_id=branch AND v.semester=term AND v.subject_id=subject
          AND (unit_filter IS NULL OR v.unit_id=unit_filter)
          AND (topic_filter IS NULL OR v.topic_id=topic_filter)
          AND EXISTS (SELECT 1 FROM scholar.review_events a
                      JOIN scholar.user_roles r ON r.user_id=a.actor_id
                      WHERE a.document_version_id=parent.id AND a.action='approve'
                        AND a.actor_id=parent.reviewed_by AND a.evidence_reference IS NOT NULL
                        AND r.role IN ('reviewer','admin'))
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=parent.id
                      AND a.action='publish' AND a.syllabus_version_id=v.id)
    ), valid AS (
        SELECT c.id
        FROM jsonb_to_recordset(refs) f(chunk_id uuid,document_version_id uuid,document_revision int,
             page_number int,start_char int,end_char int,unit_id uuid,topic_id uuid,unit_number int,
             body_hash text,title_hash text,kind text)
        JOIN scholar.document_chunks c ON c.id=f.chunk_id AND c.document_version_id=f.document_version_id
        JOIN visible s ON s.id=c.syllabus_version_id
        JOIN scholar.units u ON u.id=c.unit_id AND u.syllabus_version_id=s.id
        JOIN scholar.chunk_spans h ON h.chunk_id=c.id
        JOIN scholar.index_plans p ON p.job_id=h.job_id AND p.generation=h.generation
          AND p.syllabus_version_id=s.id
        JOIN scholar.ingestion_jobs j ON j.id=p.job_id AND j.state='completed'
          AND j.document_version_id=c.document_version_id
        JOIN scholar.document_versions v ON v.id=c.document_version_id
        JOIN scholar.documents d ON d.id=v.document_id
        JOIN scholar.embedding_models m ON m.id=p.model_id
        JOIN scholar.embeddings e ON e.chunk_id=c.id AND e.model_id=m.id AND e.dimensions=384
        CROSS JOIN LATERAL scholar.index_sections(v.id,p.sections) x
        WHERE v.publication_status='published' AND v.published_at<=now()
          AND j.idempotency_key='index:'||v.id::text||':'||s.id::text
          AND m.provider='onnx-cpu' AND m.model_name='Xenova/multilingual-e5-small'
          AND m.revision='761b726dd34fb83930e26aab4e9ac3899aa1fa78-int8-mean-l2-v1'
          AND p.signature=scholar.index_signature(v.id,s.id,p.sections)
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=v.id
                      AND a.action='publish' AND a.syllabus_version_id=s.id)
          AND (d.kind<>'exam' OR EXISTS (
              SELECT 1 FROM scholar.exam_papers paper WHERE paper.document_version_id=v.id
                AND paper.subject_id=subject AND paper.review_status='approved'
                AND paper.reviewed_by=v.reviewed_by AND paper.reviewed_at<=now()))
          AND (unit_filter IS NULL OR c.unit_id=unit_filter)
          AND (topic_filter IS NULL OR c.topic_id=topic_filter)
          AND (kind_filter IS NULL OR d.kind=kind_filter)
          AND c.unit_id=f.unit_id AND u.number=f.unit_number AND d.kind=f.kind
          AND c.topic_id IS NOT DISTINCT FROM f.topic_id AND v.revision=f.document_revision
          AND c.page_from=f.page_number AND c.page_to=f.page_number
          AND h.start_char=f.start_char AND h.end_char=f.end_char
          AND f.body_hash=encode(sha256(convert_to(c.body,'UTF8')),'hex')
          AND f.title_hash=encode(sha256(convert_to(d.title,'UTF8')),'hex')
          AND x.section_number=h.section_number AND x.page_number=c.page_from
          AND x.unit_id=c.unit_id AND x.topic_id IS NOT DISTINCT FROM c.topic_id
          AND h.start_char>=x.start_char AND h.end_char<=x.end_char
          AND c.body=substr(x.body,h.start_char-x.start_char+1,h.end_char-h.start_char)
    )
    SELECT EXISTS (SELECT 1 FROM visible)
       AND (SELECT count(DISTINCT id) FROM valid)=jsonb_array_length(refs) INTO allowed;

    INSERT INTO scholar.usage_logs(request_id,user_id,route,provider_model,latency_ms,
                                    tokens_in,tokens_out,estimated_usd,status)
    VALUES(answer_id,actor,'answer',model_name_in,elapsed_ms,input_count,output_count,0,
           CASE WHEN allowed THEN outcome ELSE 'source_changed' END);
    RETURN allowed;
END;
$body$;
