ALTER TABLE scholar.exam_papers ADD COLUMN exam_year integer
    CONSTRAINT ck_exam_papers_year CHECK (exam_year BETWEEN 1000 AND 9999
    AND (session_date IS NULL OR exam_year=extract(year FROM session_date)));
-- next
-- Retain the original reviewed transcription and unit checks without changing revision 0007.
ALTER FUNCTION scholar.record_verified_exam(uuid,uuid,uuid,jsonb) RENAME TO record_exam_v7;
-- next
CREATE FUNCTION scholar.record_verified_exam(doc uuid,scope_id uuid,actor uuid,paper jsonb)
RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $body$
BEGIN
    PERFORM scholar.record_exam_v7(doc,scope_id,actor,paper);
    IF paper->>'exam_year' IS NOT NULL THEN
        UPDATE scholar.exam_papers SET exam_year=(paper->>'exam_year')::integer
        WHERE document_version_id=doc;
    END IF;
END;
$body$;
-- next
CREATE OR REPLACE VIEW scholar.review_questions WITH (security_barrier=true) AS
SELECT q.id,q.paper_id AS document_version_id,q.number,q.page_number,q.raw_text,q.approved_text,
       q.marks,p.subject_id,p.session_label,p.session_date,p.exam_type,p.paper_code,
       ARRAY(SELECT m.unit_id FROM scholar.question_unit_mappings m WHERE m.question_id=q.id
             AND m.review_status='approved' ORDER BY m.unit_id) AS unit_ids,
       coalesce(p.exam_year,extract(year FROM p.session_date)::integer) AS exam_year
FROM scholar.exam_questions q JOIN scholar.exam_papers p ON p.document_version_id=q.paper_id
WHERE (SELECT scholar.can_review()) AND q.review_status='approved' AND p.review_status='approved';
-- next
-- A single row per question, even when a reviewer verified several unit mappings.
CREATE VIEW scholar.pyq_questions WITH (security_barrier=true) AS
SELECT q.id,scope.branch_id,scope.semester,scope.subject_id,scope.id AS syllabus_version_id,
       units.ids AS unit_ids,q.number,q.approved_text AS question_text,q.marks,
       coalesce(p.exam_year,extract(year FROM p.session_date)::integer) AS exam_year,
       p.session_label,p.session_date,p.exam_type,p.paper_code,
       d.title,v.id AS document_version_id,v.revision AS document_revision,q.page_number,
       family.id AS family_id,family.label AS family_label
FROM scholar.catalog_versions scope
JOIN scholar.document_versions parent ON parent.id=scope.document_version_id
JOIN scholar.exam_papers p ON p.subject_id=scope.subject_id
JOIN scholar.document_versions v ON v.id=p.document_version_id
JOIN scholar.documents d ON d.id=v.document_id AND d.kind='exam'
JOIN scholar.exam_questions q ON q.paper_id=v.id
JOIN scholar.document_pages page ON page.document_version_id=q.paper_id
  AND page.page_number=q.page_number
JOIN LATERAL (
    SELECT e.actor_id,e.corrected_text FROM scholar.review_events e
    WHERE e.document_version_id=v.id AND e.action='page' AND e.page_number=q.page_number
    ORDER BY e.id DESC LIMIT 1
) latest ON latest.actor_id IS NOT NULL
JOIN LATERAL (
    SELECT array_agg(m.unit_id ORDER BY u.number) AS ids
    FROM scholar.question_unit_mappings m JOIN scholar.units u ON u.id=m.unit_id
    WHERE m.question_id=q.id AND u.syllabus_version_id=scope.id
      AND m.review_status='approved' AND m.reviewed_at<=now()
      AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=m.reviewed_by
                  AND r.role IN ('reviewer','admin'))
) units ON cardinality(units.ids)>0
LEFT JOIN LATERAL (
    SELECT f.id,f.label FROM scholar.question_family_members link
    JOIN scholar.question_families f ON f.id=link.family_id AND f.subject_id=p.subject_id
    WHERE link.question_id=q.id AND link.review_status='approved' AND link.reviewed_at<=now()
      AND f.review_status='approved' AND f.reviewed_at<=now()
      AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=f.reviewed_by
                  AND r.role IN ('reviewer','admin'))
      AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=link.reviewed_by
                  AND r.role IN ('reviewer','admin'))
    ORDER BY f.id LIMIT 1
) family ON true
WHERE v.publication_status='published' AND v.published_at<=now()
  AND v.review_status='approved' AND v.reviewed_at<=now()
  AND p.review_status='approved' AND p.reviewed_at<=now() AND p.reviewed_by=v.reviewed_by
  AND q.review_status='approved' AND q.reviewed_at<=now()
  AND (p.session_date IS NULL OR p.session_date<=CURRENT_DATE)
  AND (p.exam_year IS NULL OR p.exam_year<=extract(year FROM CURRENT_DATE))
  AND strpos(coalesce(latest.corrected_text,page.cleaned_text,page.raw_text),q.approved_text)>0
  AND EXISTS (SELECT 1 FROM scholar.user_roles r WHERE r.user_id=q.reviewed_by
              AND r.role IN ('reviewer','admin'))
  AND EXISTS (SELECT 1 FROM scholar.review_events a JOIN scholar.user_roles r ON r.user_id=a.actor_id
              WHERE a.document_version_id=parent.id AND a.actor_id=parent.reviewed_by
                AND a.action='approve' AND a.evidence_reference IS NOT NULL
                AND r.role IN ('reviewer','admin'))
  AND EXISTS (SELECT 1 FROM scholar.review_events a JOIN scholar.user_roles r ON r.user_id=a.actor_id
              WHERE a.document_version_id=v.id AND a.actor_id=v.reviewed_by
                AND a.action='approve' AND a.evidence_reference IS NOT NULL
                AND a.syllabus_version_id=scope.id AND r.role IN ('reviewer','admin'))
  AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=parent.id
              AND a.action='publish' AND a.syllabus_version_id=scope.id)
  AND EXISTS (SELECT 1 FROM scholar.review_events a WHERE a.document_version_id=v.id
              AND a.action='publish' AND a.syllabus_version_id=scope.id);
-- next
CREATE VIEW scholar.review_pyq_families WITH (security_barrier=true) AS
SELECT f.id,f.subject_id,f.label,f.review_status,f.xmin::text::bigint AS revision,
       ARRAY(SELECT m.question_id FROM scholar.question_family_members m
             WHERE m.family_id=f.id AND m.review_status='approved' ORDER BY m.question_id) AS question_ids
FROM scholar.question_families f WHERE (SELECT scholar.can_review());
-- next
-- Serialize membership changes with approval and withdrawal. Never infer equivalence from text.
CREATE FUNCTION scholar.review_pyq_family(
    target uuid,expected bigint,scope_id uuid,group_label text,members uuid[],confirmed boolean
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $body$
DECLARE actor uuid; subj uuid; family uuid; eligible integer; sittings integer; old record;
BEGIN
    SELECT r.user_id INTO actor FROM scholar.user_roles r
    WHERE r.user_id=scholar.session_owner() AND r.role IN ('reviewer','admin')
    ORDER BY r.role LIMIT 1 FOR SHARE;
    IF actor IS NULL THEN RAISE EXCEPTION 'Staff only' USING ERRCODE='42501'; END IF;
    IF confirmed IS DISTINCT FROM true OR (target IS NULL)<>(expected IS NULL)
       OR (members IS NULL AND target IS NULL)
       OR (members IS NOT NULL AND (cardinality(members) NOT BETWEEN 2 AND 100
         OR scope_id IS NULL OR coalesce(length(btrim(group_label)),0) NOT BETWEEN 1 AND 160
         OR group_label ~ '[[:cntrl:]]'
         OR (SELECT count(DISTINCT x) FROM unnest(members) x)<>cardinality(members)))
    THEN RAISE EXCEPTION 'Invalid review' USING ERRCODE='22023'; END IF;
    PERFORM pg_advisory_xact_lock(7246198302);
    IF target IS NOT NULL THEN
        SELECT f.id,f.subject_id,f.review_status,f.xmin::text::bigint AS revision INTO old
        FROM scholar.question_families f WHERE f.id=target FOR UPDATE;
        IF NOT FOUND OR old.revision<>expected OR old.review_status<>'approved' THEN
            RAISE EXCEPTION 'Stale family' USING ERRCODE='P0001';
        END IF;
    END IF;
    IF members IS NULL THEN
        UPDATE scholar.question_families SET review_status='rejected',reviewed_by=actor,
            reviewed_at=now() WHERE id=target;
        family:=target;
    ELSE
        SELECT subject_id INTO subj FROM scholar.catalog_versions WHERE id=scope_id;
        SELECT count(*),count(DISTINCT (q.exam_year,lower(btrim(q.session_label)),
                                         lower(btrim(q.exam_type)))) FILTER (WHERE q.exam_year IS NOT NULL)
            INTO eligible,sittings FROM scholar.pyq_questions q
            WHERE q.syllabus_version_id=scope_id AND q.id=ANY(members);
        IF subj IS NULL OR eligible<>cardinality(members) OR sittings<2 OR EXISTS (
            SELECT 1 FROM scholar.question_family_members m
            JOIN scholar.question_families f ON f.id=m.family_id
            WHERE m.question_id=ANY(members) AND m.review_status='approved'
              AND f.review_status='approved' AND f.id IS DISTINCT FROM target
        ) THEN RAISE EXCEPTION 'Check group and source scope' USING ERRCODE='P0001'; END IF;
        IF target IS NULL THEN
            INSERT INTO scholar.question_families(subject_id,label,review_status,reviewed_by,reviewed_at)
            VALUES(subj,btrim(group_label),'approved',actor,now()) RETURNING id INTO family;
        ELSE
            IF old.subject_id<>subj OR NOT EXISTS (
                SELECT 1 FROM scholar.question_family_members m JOIN scholar.exam_questions q
                ON q.id=m.question_id JOIN scholar.review_events a ON a.document_version_id=q.paper_id
                WHERE m.family_id=target AND m.review_status='approved' AND a.action='approve'
                    AND a.syllabus_version_id=scope_id
            ) THEN RAISE EXCEPTION 'Wrong scope' USING ERRCODE='P0001'; END IF;
            UPDATE scholar.question_families SET label=btrim(group_label),reviewed_by=actor,
                reviewed_at=now() WHERE id=target;
            family:=target;
        END IF;
    END IF;
    UPDATE scholar.question_family_members SET review_status='rejected',reviewed_by=actor,
        reviewed_at=now() WHERE family_id=family AND review_status='approved';
    INSERT INTO scholar.question_family_members(family_id,question_id,review_status,reviewed_by,reviewed_at)
    SELECT family,x,'approved',actor,now() FROM unnest(members) x
    ON CONFLICT (family_id,question_id) DO UPDATE
        SET review_status='approved',reviewed_by=actor,reviewed_at=now();
    INSERT INTO scholar.audit_logs(actor_id,action,target_type,target_id,details)
    VALUES(actor,CASE WHEN members IS NULL THEN 'pyq.withdraw' ELSE 'pyq.review' END,
           'question_family',family,jsonb_build_object('scope_id',scope_id,'members',members));
    RETURN family;
END;
$body$;
