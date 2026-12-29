-- The API supplies validated fields. This fixed command has no dynamic SQL or role changes.
CREATE FUNCTION scholar.write_catalog(
    resource text, item uuid, expected bigint, fields jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $body$
DECLARE
    actor uuid;
    result_id uuid;
    parent uuid;
    source_id uuid;
    locked_source uuid;
    allowed text[];
    changed jsonb;
BEGIN
    SELECT user_id INTO actor FROM scholar.user_roles
    WHERE user_id = (SELECT scholar.session_owner()) AND role = 'admin' FOR SHARE;
    IF actor IS NULL THEN
        RAISE EXCEPTION 'Admin required' USING ERRCODE = '42501';
    END IF;
    IF (item IS NULL) <> (expected IS NULL) OR fields IS NULL
       OR jsonb_typeof(fields) <> 'object' OR fields = '{}'::jsonb THEN
        RAISE EXCEPTION 'Invalid command' USING ERRCODE = '22023';
    END IF;

    -- Serialize catalog writes with the private pilot importer. All waits are bounded by the API.
    PERFORM pg_advisory_xact_lock(7246198302);
    CASE resource
        WHEN 'branches', 'subjects' THEN allowed := ARRAY['code','name'];
        WHEN 'semesters' THEN allowed := ARRAY['number'];
        WHEN 'versions' THEN
            allowed := ARRAY['scheme','effective_from','document_version_id'];
            IF item IS NULL THEN
                allowed := allowed || ARRAY['branch_id','semester_id','subject_id'];
            END IF;
        WHEN 'units' THEN
            allowed := ARRAY['title'];
            IF item IS NULL THEN allowed := allowed || ARRAY['syllabus_version_id','number']; END IF;
        WHEN 'topics' THEN
            allowed := ARRAY['title'];
            IF item IS NULL THEN allowed := allowed || ARRAY['unit_id','position']; END IF;
        ELSE RAISE EXCEPTION 'Unknown command' USING ERRCODE = '22023';
    END CASE;
    IF (fields - allowed) <> '{}'::jsonb OR EXISTS (
        SELECT 1 FROM jsonb_each(fields) WHERE value = 'null'::jsonb AND key <> 'effective_from'
    ) THEN
        RAISE EXCEPTION 'Invalid field' USING ERRCODE = '22023';
    END IF;

    -- Renaming a shared selector would otherwise rewrite historical or sourced records.
    IF resource IN ('branches','subjects','semesters') AND item IS NOT NULL THEN
        IF EXISTS (
            SELECT 1 FROM scholar.syllabus_versions v
            WHERE (v.status <> 'draft' OR v.document_version_id IS NOT NULL)
              AND CASE resource WHEN 'branches' THEN v.branch_id
                   WHEN 'subjects' THEN v.subject_id ELSE v.semester_id END = item
        ) THEN
            RAISE EXCEPTION 'Locked selector' USING ERRCODE = 'P0001';
        END IF;
    END IF;

    IF resource = 'versions' THEN
        source_id := (fields->>'document_version_id')::uuid;
        IF item IS NOT NULL THEN
            SELECT v.document_version_id INTO locked_source FROM scholar.syllabus_versions v
            WHERE v.id = item AND v.status = 'draft' AND v.xmin::text::bigint = expected FOR UPDATE;
            IF NOT FOUND OR (locked_source IS NOT NULL AND
                (source_id IS DISTINCT FROM locked_source AND fields ? 'document_version_id'
                 OR fields ? 'scheme')) THEN
                RAISE EXCEPTION 'Locked or stale version' USING ERRCODE = 'P0001';
            END IF;
            source_id := coalesce(source_id, locked_source);
        END IF;
    ELSIF resource IN ('units','topics') THEN
        IF resource = 'units' AND item IS NULL THEN
            parent := (fields->>'syllabus_version_id')::uuid;
        ELSIF resource = 'units' THEN
            SELECT syllabus_version_id INTO parent FROM scholar.units WHERE id = item;
        ELSIF item IS NULL THEN
            SELECT syllabus_version_id INTO parent FROM scholar.units
            WHERE id = (fields->>'unit_id')::uuid;
        ELSE
            SELECT u.syllabus_version_id INTO parent
            FROM scholar.units u JOIN scholar.topics t ON u.id = t.unit_id WHERE t.id = item;
        END IF;
        SELECT v.document_version_id INTO source_id FROM scholar.syllabus_versions v
        WHERE v.id = parent AND v.status = 'draft' FOR UPDATE;
        IF source_id IS NULL THEN
            RAISE EXCEPTION 'Approved source required on draft' USING ERRCODE = 'P0001';
        END IF;
    END IF;
    IF source_id IS NOT NULL THEN
        PERFORM 1 FROM scholar.document_versions dv
        JOIN scholar.documents d ON d.id = dv.document_id
        WHERE dv.id = source_id AND d.kind = 'syllabus' AND dv.review_status = 'approved'
          AND dv.reviewed_by IS NOT NULL AND dv.reviewed_at <= CURRENT_TIMESTAMP
          AND dv.publication_status IN ('unpublished','published') FOR SHARE OF dv,d;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Source unavailable' USING ERRCODE = 'P0001';
        END IF;
    END IF;

    IF item IS NULL THEN
        CASE resource
            WHEN 'branches' THEN
                INSERT INTO scholar.branches(code, name)
                VALUES (fields->>'code', fields->>'name') RETURNING id INTO result_id;
            WHEN 'subjects' THEN
                INSERT INTO scholar.subjects(code, name)
                VALUES (fields->>'code', fields->>'name') RETURNING id INTO result_id;
            WHEN 'semesters' THEN
                INSERT INTO scholar.semesters(number)
                VALUES ((fields->>'number')::smallint) RETURNING id INTO result_id;
            WHEN 'versions' THEN
                INSERT INTO scholar.syllabus_versions
                    (branch_id, semester_id, subject_id, scheme, effective_from, document_version_id)
                VALUES ((fields->>'branch_id')::uuid, (fields->>'semester_id')::uuid,
                        (fields->>'subject_id')::uuid, fields->>'scheme',
                        (fields->>'effective_from')::date, source_id)
                RETURNING id INTO result_id;
            WHEN 'units' THEN
                INSERT INTO scholar.units(syllabus_version_id, number, title)
                VALUES (parent, (fields->>'number')::smallint, fields->>'title')
                RETURNING id INTO result_id;
            WHEN 'topics' THEN
                INSERT INTO scholar.topics(unit_id, position, title)
                VALUES ((fields->>'unit_id')::uuid, (fields->>'position')::integer, fields->>'title')
                RETURNING id INTO result_id;
        END CASE;
    ELSE
        CASE resource
            WHEN 'branches' THEN
                UPDATE scholar.branches SET code = coalesce(fields->>'code', code),
                    name = coalesce(fields->>'name', name)
                WHERE id = item AND xmin::text::bigint = expected RETURNING id INTO result_id;
            WHEN 'subjects' THEN
                UPDATE scholar.subjects SET code = coalesce(fields->>'code', code),
                    name = coalesce(fields->>'name', name)
                WHERE id = item AND xmin::text::bigint = expected RETURNING id INTO result_id;
            WHEN 'semesters' THEN
                UPDATE scholar.semesters SET number = (fields->>'number')::smallint
                WHERE id = item AND xmin::text::bigint = expected RETURNING id INTO result_id;
            WHEN 'versions' THEN
                UPDATE scholar.syllabus_versions SET scheme = coalesce(fields->>'scheme', scheme),
                    document_version_id = source_id,
                    effective_from = CASE WHEN fields ? 'effective_from'
                                      THEN (fields->>'effective_from')::date ELSE effective_from END
                WHERE id = item AND status = 'draft' AND xmin::text::bigint = expected
                RETURNING id INTO result_id;
            WHEN 'units' THEN
                UPDATE scholar.units SET title = fields->>'title'
                WHERE id = item AND xmin::text::bigint = expected RETURNING id INTO result_id;
            WHEN 'topics' THEN
                UPDATE scholar.topics SET title = fields->>'title'
                WHERE id = item AND xmin::text::bigint = expected RETURNING id INTO result_id;
        END CASE;
    END IF;
    IF result_id IS NULL THEN
        RAISE EXCEPTION 'Stale edit' USING ERRCODE = 'P0001';
    END IF;
    SELECT jsonb_agg(k ORDER BY k) INTO changed FROM jsonb_object_keys(fields) AS keys(k);
    INSERT INTO scholar.audit_logs(actor_id, action, target_type, target_id, details)
    VALUES (actor, CASE WHEN item IS NULL THEN 'catalog.created' ELSE 'catalog.updated' END,
            resource, result_id, jsonb_build_object('fields', changed));
    RETURN result_id;
END;
$body$;
