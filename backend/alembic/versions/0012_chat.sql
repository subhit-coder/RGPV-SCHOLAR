ALTER TABLE scholar.conversations ADD COLUMN revision bigint NOT NULL DEFAULT 0;
-- next
ALTER TABLE scholar.messages ADD COLUMN turn_revision bigint,
    ADD COLUMN details jsonb NOT NULL DEFAULT '{}'::jsonb;
-- next
CREATE UNIQUE INDEX ix_message_turn ON scholar.messages (conversation_id,turn_revision,role);
-- next
-- Only an owned, saved quotation can be checked. No arbitrary chunk lookup.
CREATE FUNCTION scholar.chat_quote_visible(message_id uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $body$
    SELECT EXISTS (
        SELECT 1 FROM scholar.messages msg
        JOIN scholar.conversations chat ON chat.id=msg.conversation_id
        JOIN scholar.catalog_versions s ON s.id=chat.syllabus_version_id
        JOIN scholar.document_versions parent ON parent.id=s.document_version_id
        CROSS JOIN LATERAL jsonb_to_record(msg.source_refs->0) AS ref(
            chunk_id uuid,document_version_id uuid,document_revision int,syllabus_version_id uuid,
            page_number int,start_char int,end_char int,unit_id uuid,topic_id uuid,unit_number int,
            title text,kind text)
        JOIN scholar.document_chunks c ON c.id=ref.chunk_id AND c.syllabus_version_id=s.id
        JOIN scholar.units u ON u.id=c.unit_id AND u.syllabus_version_id=s.id
        JOIN scholar.chunk_spans h ON h.chunk_id=c.id
        JOIN scholar.index_plans p ON p.job_id=h.job_id AND p.generation=h.generation
             AND p.syllabus_version_id=s.id
        JOIN scholar.ingestion_jobs j ON j.id=p.job_id AND j.state='completed'
             AND j.document_version_id=c.document_version_id
        JOIN scholar.document_versions v ON v.id=c.document_version_id
        JOIN scholar.documents d ON d.id=v.document_id
        CROSS JOIN LATERAL scholar.index_sections(v.id,p.sections) x
        WHERE msg.id=message_id AND msg.role='assistant'
          AND chat.user_id=scholar.session_owner() AND ref.syllabus_version_id=s.id
          AND v.publication_status='published' AND v.published_at<=now()
          AND v.review_status='approved' AND v.reviewed_at<=now()
          AND EXISTS (SELECT 1 FROM scholar.review_events a JOIN scholar.user_roles r
                      ON r.user_id=a.actor_id WHERE a.document_version_id=parent.id
                      AND a.actor_id=parent.reviewed_by AND a.action='approve'
                      AND a.evidence_reference IS NOT NULL AND r.role IN ('reviewer','admin'))
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=parent.id
                      AND a.action='publish' AND a.syllabus_version_id=s.id)
          AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=v.id
                      AND a.action='publish' AND a.syllabus_version_id=s.id)
          AND (d.kind<>'exam' OR EXISTS (
              SELECT 1 FROM scholar.exam_papers e WHERE e.document_version_id=v.id
                AND e.subject_id=s.subject_id AND e.review_status='approved'
                AND e.reviewed_by=v.reviewed_by AND e.reviewed_at<=now()))
          AND p.signature=scholar.index_signature(v.id,s.id,p.sections)
          AND ref.document_version_id=v.id AND ref.document_revision=v.revision
          AND ref.title=d.title AND ref.kind=d.kind AND ref.unit_id=c.unit_id
          AND ref.unit_number=u.number AND ref.topic_id IS NOT DISTINCT FROM c.topic_id
          AND ref.page_number=c.page_from AND c.page_from=c.page_to
          AND x.section_number=h.section_number AND x.page_number=c.page_from
          AND x.unit_id=c.unit_id AND x.topic_id IS NOT DISTINCT FROM c.topic_id
          AND h.start_char>=x.start_char AND h.end_char<=x.end_char
          AND c.body=substr(x.body,h.start_char-x.start_char+1,h.end_char-h.start_char)
          AND ref.start_char>=h.start_char AND ref.end_char<=h.end_char
          AND ref.end_char>ref.start_char
          AND msg.content=substr(c.body,ref.start_char-h.start_char+1,ref.end_char-ref.start_char)
    )
$body$;
-- next
CREATE FUNCTION scholar.write_chat(
    operation text,target uuid,expected bigint,scope_id uuid,label text,turn uuid,
    question text,reply text,options jsonb,result jsonb,refs jsonb
) RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE
    actor uuid:=scholar.session_owner();
    chat scholar.conversations%ROWTYPE;
    saved scholar.messages%ROWTYPE;
    assistant_id uuid;
    stamp timestamptz;
BEGIN
    IF actor IS NULL THEN RAISE EXCEPTION 'Inactive session' USING ERRCODE='42501'; END IF;
    IF target IS NULL OR coalesce(operation,'') NOT IN ('create','rename','delete','append')
       OR (operation IN ('create','rename') AND (coalesce(length(btrim(label)),0) NOT BETWEEN 1 AND 200
           OR label ~ '[[:cntrl:]]'))
    THEN RAISE EXCEPTION 'Invalid chat operation' USING ERRCODE='22023'; END IF;

    IF operation='create' THEN
        IF NOT EXISTS (SELECT 1 FROM scholar.catalog_versions v WHERE v.id=scope_id)
        THEN RAISE EXCEPTION 'Unavailable' USING ERRCODE='P0002'; END IF;
        INSERT INTO scholar.conversations(id,user_id,syllabus_version_id,title)
        VALUES(target,actor,scope_id,btrim(label));
        RETURN 0;
    END IF;
    SELECT * INTO chat FROM scholar.conversations c
        WHERE c.id=target AND c.user_id=actor FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Unavailable' USING ERRCODE='P0002'; END IF;
    IF operation='append' THEN
        IF NOT EXISTS (SELECT 1 FROM scholar.catalog_versions v
                       WHERE v.id=chat.syllabus_version_id AND v.id=scope_id)
        THEN RAISE EXCEPTION 'Unavailable' USING ERRCODE='P0002'; END IF;
        IF turn IS NULL OR coalesce(length(btrim(question)),0) NOT BETWEEN 1 AND 1500
           OR coalesce(length(btrim(reply)),0) NOT BETWEEN 1 AND 1500
           OR jsonb_typeof(options) IS DISTINCT FROM 'object'
           OR jsonb_typeof(result) IS DISTINCT FROM 'object'
           OR jsonb_typeof(refs) IS DISTINCT FROM 'array'
           OR jsonb_array_length(refs)>41 OR octet_length(options::text)>8192
           OR octet_length(result::text)>32768 OR octet_length(refs::text)>65536
        THEN RAISE EXCEPTION 'Invalid turn' USING ERRCODE='22023'; END IF;
        SELECT * INTO saved FROM scholar.messages m
            WHERE m.conversation_id=target AND m.turn_id=turn AND m.role='user';
        IF FOUND THEN
            IF saved.content=question AND saved.details=options AND saved.turn_revision IS NOT NULL
            THEN RETURN saved.turn_revision; END IF;
            RAISE EXCEPTION 'Turn already used' USING ERRCODE='P0001';
        END IF;
    END IF;
    IF expected IS DISTINCT FROM chat.revision THEN
        RAISE EXCEPTION 'Stale revision' USING ERRCODE='P0001';
    END IF;
    IF operation='delete' THEN
        DELETE FROM scholar.conversations WHERE id=target AND user_id=actor;
        RETURN chat.revision;
    END IF;
    stamp:=clock_timestamp();
    UPDATE scholar.conversations SET updated_at=stamp, revision=revision+1,
        title=CASE WHEN operation='rename' THEN btrim(label) ELSE title END
        WHERE id=target AND user_id=actor;
    IF operation='append' THEN
        INSERT INTO scholar.messages(conversation_id,turn_id,turn_revision,role,content,details,created_at)
        VALUES(target,turn,chat.revision+1,'user',question,options,stamp);
        INSERT INTO scholar.messages(conversation_id,turn_id,turn_revision,role,content,details,
                                     source_refs,created_at)
        VALUES(target,turn,chat.revision+1,'assistant',reply,result,refs,stamp)
        RETURNING id INTO assistant_id;
        IF result->'response'->'explanation'->>'status'='answered'
           AND NOT scholar.chat_quote_visible(assistant_id)
        THEN RAISE EXCEPTION 'Quote unavailable' USING ERRCODE='P0001'; END IF;
    END IF;
    RETURN chat.revision+1;
END;
$body$;
