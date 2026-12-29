CREATE TABLE scholar.branches (
    code VARCHAR(64) NOT NULL,
    name TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_branches PRIMARY KEY (id),
    CONSTRAINT ck_branches_labels CHECK (btrim(code) <> '' AND btrim(name) <> ''),
    CONSTRAINT uq_branches_code UNIQUE (code)
);
-- next
CREATE TABLE scholar.documents (
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_documents PRIMARY KEY (id),
    CONSTRAINT ck_documents_kind CHECK (kind IN ('syllabus','exam','notes')),
    CONSTRAINT ck_documents_title CHECK (btrim(title) <> '')
);
-- next
CREATE TABLE scholar.embedding_models (
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    revision TEXT NOT NULL,
    dimensions INTEGER NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_embedding_models PRIMARY KEY (id),
    CONSTRAINT uq_embedding_models_provider_model_name_revision_dimensions UNIQUE (provider, model_name, revision, dimensions),
    CONSTRAINT uq_embedding_models_id_dimensions UNIQUE (id, dimensions),
    CONSTRAINT ck_embedding_models_dimensions CHECK (dimensions BETWEEN 1 AND 16000)
);
-- next
CREATE TABLE scholar.profiles (
    id UUID NOT NULL,
    display_name VARCHAR(120),
    language TEXT DEFAULT 'en' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_profiles PRIMARY KEY (id),
    CONSTRAINT ck_profiles_language CHECK (language IN ('en','hi','hinglish')),
    CONSTRAINT fk_profiles_id FOREIGN KEY(id) REFERENCES auth.users (id) ON DELETE CASCADE
);
-- next
CREATE TABLE scholar.roles (
    name TEXT NOT NULL,
    CONSTRAINT pk_roles PRIMARY KEY (name),
    CONSTRAINT ck_roles_role CHECK (name IN ('student','reviewer','admin'))
);
-- next
CREATE TABLE scholar.semesters (
    number SMALLINT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_semesters PRIMARY KEY (id),
    CONSTRAINT ck_semesters_number CHECK (number BETWEEN 1 AND 8),
    CONSTRAINT uq_semesters_number UNIQUE (number)
);
-- next
CREATE TABLE scholar.subjects (
    code VARCHAR(64) NOT NULL,
    name TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_subjects PRIMARY KEY (id),
    CONSTRAINT ck_subjects_labels CHECK (btrim(code) <> '' AND btrim(name) <> ''),
    CONSTRAINT uq_subjects_code UNIQUE (code)
);
-- next
CREATE TABLE scholar.audit_logs (
    actor_id UUID,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id UUID,
    details JSONB DEFAULT '{}' NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_audit_logs PRIMARY KEY (id),
    CONSTRAINT ck_audit_logs_details CHECK (jsonb_typeof(details) = 'object'),
    CONSTRAINT fk_audit_logs_actor_id FOREIGN KEY(actor_id) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_audit_actor ON scholar.audit_logs (actor_id, created_at);
-- next
CREATE INDEX ix_audit_target ON scholar.audit_logs (target_type, target_id, created_at);
-- next
CREATE TABLE scholar.document_versions (
    document_id UUID NOT NULL,
    revision INTEGER NOT NULL,
    source_url TEXT,
    storage_key TEXT,
    sha256 VARCHAR(64) NOT NULL,
    rights TEXT NOT NULL,
    uploaded_by UUID,
    publication_status TEXT DEFAULT 'unpublished' NOT NULL,
    published_at TIMESTAMP WITH TIME ZONE,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_document_versions_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_document_versions PRIMARY KEY (id),
    CONSTRAINT uq_document_versions_document_id_revision UNIQUE (document_id, revision),
    CONSTRAINT ck_document_versions_revision CHECK (revision > 0),
    CONSTRAINT ck_document_versions_checksum CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_document_versions_rights CHECK (btrim(rights) <> ''),
    CONSTRAINT ck_document_versions_source CHECK (coalesce(btrim(source_url), '') <> '' OR coalesce(btrim(storage_key), '') <> ''),
    CONSTRAINT ck_document_versions_publication CHECK (publication_status IN ('unpublished','published','withdrawn','superseded')),
    CONSTRAINT ck_document_versions_approved_before_publication CHECK (publication_status <> 'published' OR (review_status = 'approved' AND reviewed_at IS NOT NULL AND published_at IS NOT NULL)),
    CONSTRAINT fk_document_versions_document_id FOREIGN KEY(document_id) REFERENCES scholar.documents (id),
    CONSTRAINT uq_document_versions_storage_key UNIQUE (storage_key),
    CONSTRAINT uq_document_versions_sha256 UNIQUE (sha256),
    CONSTRAINT fk_document_versions_uploaded_by FOREIGN KEY(uploaded_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL,
    CONSTRAINT fk_document_versions_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE TABLE scholar.question_families (
    subject_id UUID NOT NULL,
    label TEXT NOT NULL,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_question_families_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_question_families PRIMARY KEY (id),
    CONSTRAINT uq_question_families_subject_id_label UNIQUE (subject_id, label),
    CONSTRAINT fk_question_families_subject_id FOREIGN KEY(subject_id) REFERENCES scholar.subjects (id),
    CONSTRAINT fk_question_families_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE TABLE scholar.usage_logs (
    request_id UUID NOT NULL,
    user_id UUID,
    route TEXT NOT NULL,
    provider_model TEXT,
    latency_ms INTEGER NOT NULL,
    tokens_in INTEGER,
    tokens_out INTEGER,
    estimated_usd NUMERIC(14, 8),
    status TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_usage_logs PRIMARY KEY (id),
    CONSTRAINT ck_usage_logs_usage CHECK (latency_ms >= 0 AND tokens_in >= 0 AND tokens_out >= 0),
    CONSTRAINT ck_usage_logs_cost CHECK (estimated_usd >= 0 AND estimated_usd <> 'NaN'::numeric),
    CONSTRAINT uq_usage_logs_request_id UNIQUE (request_id),
    CONSTRAINT fk_usage_logs_user_id FOREIGN KEY(user_id) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_usage_owner ON scholar.usage_logs (user_id, created_at);
-- next
CREATE INDEX ix_usage_status ON scholar.usage_logs (status, created_at);
-- next
CREATE TABLE scholar.user_roles (
    user_id UUID NOT NULL,
    role TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role),
    CONSTRAINT fk_user_roles_user_id FOREIGN KEY(user_id) REFERENCES scholar.profiles (id) ON DELETE CASCADE,
    CONSTRAINT fk_user_roles_role FOREIGN KEY(role) REFERENCES scholar.roles (name)
);
-- next
CREATE TABLE scholar.document_pages (
    document_version_id UUID NOT NULL,
    page_number INTEGER NOT NULL,
    raw_text TEXT NOT NULL,
    cleaned_text TEXT,
    used_ocr BOOLEAN DEFAULT false NOT NULL,
    CONSTRAINT pk_document_pages PRIMARY KEY (document_version_id, page_number),
    CONSTRAINT ck_document_pages_number CHECK (page_number > 0),
    CONSTRAINT fk_document_pages_document_version_id FOREIGN KEY(document_version_id) REFERENCES scholar.document_versions (id)
);
-- next
CREATE TABLE scholar.exam_papers (
    document_version_id UUID NOT NULL,
    subject_id UUID NOT NULL,
    session_label TEXT NOT NULL,
    session_date DATE,
    exam_type TEXT NOT NULL,
    paper_code TEXT,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_exam_papers_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_exam_papers PRIMARY KEY (document_version_id),
    CONSTRAINT ck_exam_papers_labels CHECK (btrim(session_label) <> '' AND btrim(exam_type) <> ''),
    CONSTRAINT fk_exam_papers_document_version_id FOREIGN KEY(document_version_id) REFERENCES scholar.document_versions (id),
    CONSTRAINT fk_exam_papers_subject_id FOREIGN KEY(subject_id) REFERENCES scholar.subjects (id),
    CONSTRAINT fk_exam_papers_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_exam_label ON scholar.exam_papers (subject_id, session_label);
-- next
CREATE INDEX ix_exam_session ON scholar.exam_papers (subject_id, exam_type, session_date);
-- next
CREATE TABLE scholar.ingestion_jobs (
    document_version_id UUID NOT NULL,
    idempotency_key TEXT NOT NULL,
    state TEXT DEFAULT 'queued' NOT NULL,
    attempts INTEGER DEFAULT '0' NOT NULL,
    lease_until TIMESTAMP WITH TIME ZONE,
    error_code TEXT,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ingestion_jobs PRIMARY KEY (id),
    CONSTRAINT ck_ingestion_jobs_attempts CHECK (attempts >= 0),
    CONSTRAINT ck_ingestion_jobs_state CHECK (state IN ('queued','running','review_required','indexing','completed','failed')),
    CONSTRAINT fk_ingestion_jobs_document_version_id FOREIGN KEY(document_version_id) REFERENCES scholar.document_versions (id),
    CONSTRAINT uq_ingestion_jobs_idempotency_key UNIQUE (idempotency_key)
);
-- next
CREATE INDEX ix_ingestion_jobs_document_version_id ON scholar.ingestion_jobs (document_version_id);
-- next
CREATE INDEX ix_ingestion_queue ON scholar.ingestion_jobs (state, lease_until, created_at);
-- next
CREATE TABLE scholar.syllabus_versions (
    branch_id UUID NOT NULL,
    semester_id UUID NOT NULL,
    subject_id UUID NOT NULL,
    scheme TEXT NOT NULL,
    effective_from DATE,
    document_version_id UUID,
    status TEXT DEFAULT 'draft' NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_syllabus_versions PRIMARY KEY (id),
    CONSTRAINT uq_syllabus_versions_branch_id_semester_id_subject_id_scheme UNIQUE (branch_id, semester_id, subject_id, scheme),
    CONSTRAINT ck_syllabus_versions_scheme CHECK (btrim(scheme) <> ''),
    CONSTRAINT ck_syllabus_versions_status CHECK (status IN ('draft','published','withdrawn')),
    CONSTRAINT ck_syllabus_versions_source CHECK (status <> 'published' OR document_version_id IS NOT NULL),
    CONSTRAINT fk_syllabus_versions_branch_id FOREIGN KEY(branch_id) REFERENCES scholar.branches (id),
    CONSTRAINT fk_syllabus_versions_semester_id FOREIGN KEY(semester_id) REFERENCES scholar.semesters (id),
    CONSTRAINT fk_syllabus_versions_subject_id FOREIGN KEY(subject_id) REFERENCES scholar.subjects (id),
    CONSTRAINT fk_syllabus_versions_document_version_id FOREIGN KEY(document_version_id) REFERENCES scholar.document_versions (id)
);
-- next
CREATE INDEX ix_syllabus_versions_subject_id ON scholar.syllabus_versions (subject_id);
-- next
CREATE TABLE scholar.conversations (
    user_id UUID NOT NULL,
    syllabus_version_id UUID NOT NULL,
    title VARCHAR(200) NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_conversations PRIMARY KEY (id),
    CONSTRAINT ck_conversations_title CHECK (btrim(title) <> ''),
    CONSTRAINT fk_conversations_user_id FOREIGN KEY(user_id) REFERENCES scholar.profiles (id) ON DELETE CASCADE,
    CONSTRAINT fk_conversations_syllabus_version_id FOREIGN KEY(syllabus_version_id) REFERENCES scholar.syllabus_versions (id)
);
-- next
CREATE INDEX ix_conversation_owner ON scholar.conversations (user_id, updated_at, id);
-- next
CREATE TABLE scholar.exam_questions (
    paper_id UUID NOT NULL,
    number TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    approved_text TEXT,
    marks NUMERIC(6, 2),
    page_number INTEGER NOT NULL,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_exam_questions_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_exam_questions PRIMARY KEY (id),
    CONSTRAINT uq_exam_questions_paper_id_number UNIQUE (paper_id, number),
    CONSTRAINT fk_exam_questions_paper_id_page_number FOREIGN KEY(paper_id, page_number) REFERENCES scholar.document_pages (document_version_id, page_number),
    CONSTRAINT ck_exam_questions_marks CHECK (marks >= 0 AND marks <> 'NaN'::numeric),
    CONSTRAINT ck_exam_questions_number CHECK (btrim(number) <> ''),
    CONSTRAINT ck_exam_questions_approved_text CHECK (review_status <> 'approved' OR coalesce(btrim(approved_text), '') <> ''),
    CONSTRAINT fk_exam_questions_paper_id FOREIGN KEY(paper_id) REFERENCES scholar.exam_papers (document_version_id),
    CONSTRAINT fk_exam_questions_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_question_filter ON scholar.exam_questions (paper_id, review_status, marks);
-- next
CREATE TABLE scholar.units (
    syllabus_version_id UUID NOT NULL,
    number SMALLINT NOT NULL,
    title TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_units PRIMARY KEY (id),
    CONSTRAINT uq_units_syllabus_version_id_number UNIQUE (syllabus_version_id, number),
    CONSTRAINT uq_units_id_syllabus_version_id UNIQUE (id, syllabus_version_id),
    CONSTRAINT ck_units_label CHECK (number > 0 AND btrim(title) <> ''),
    CONSTRAINT fk_units_syllabus_version_id FOREIGN KEY(syllabus_version_id) REFERENCES scholar.syllabus_versions (id)
);
-- next
CREATE TABLE scholar.messages (
    conversation_id UUID NOT NULL,
    turn_id UUID NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    source_refs JSONB DEFAULT '[]' NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_messages PRIMARY KEY (id),
    CONSTRAINT uq_messages_conversation_id_turn_id_role UNIQUE (conversation_id, turn_id, role),
    CONSTRAINT ck_messages_role CHECK (role IN ('user','assistant')),
    CONSTRAINT ck_messages_source_refs CHECK (jsonb_typeof(source_refs) = 'array'),
    CONSTRAINT fk_messages_conversation_id FOREIGN KEY(conversation_id) REFERENCES scholar.conversations (id) ON DELETE CASCADE
);
-- next
CREATE INDEX ix_message_history ON scholar.messages (conversation_id, created_at, id);
-- next
CREATE TABLE scholar.question_family_members (
    family_id UUID NOT NULL,
    question_id UUID NOT NULL,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_question_family_members_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_question_family_members PRIMARY KEY (family_id, question_id),
    CONSTRAINT fk_question_family_members_family_id FOREIGN KEY(family_id) REFERENCES scholar.question_families (id),
    CONSTRAINT fk_question_family_members_question_id FOREIGN KEY(question_id) REFERENCES scholar.exam_questions (id),
    CONSTRAINT fk_question_family_members_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_question_family_members_question_id ON scholar.question_family_members (question_id);
-- next
CREATE TABLE scholar.question_unit_mappings (
    question_id UUID NOT NULL,
    unit_id UUID NOT NULL,
    confidence NUMERIC(4, 3),
    rationale TEXT,
    review_status TEXT DEFAULT 'draft' NOT NULL CONSTRAINT ck_question_unit_mappings_review CHECK (review_status IN ('draft','approved','rejected')),
    reviewed_by UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_question_unit_mappings PRIMARY KEY (question_id, unit_id),
    CONSTRAINT ck_question_unit_mappings_confidence CHECK (confidence BETWEEN 0 AND 1),
    CONSTRAINT fk_question_unit_mappings_question_id FOREIGN KEY(question_id) REFERENCES scholar.exam_questions (id),
    CONSTRAINT fk_question_unit_mappings_unit_id FOREIGN KEY(unit_id) REFERENCES scholar.units (id),
    CONSTRAINT fk_question_unit_mappings_reviewed_by FOREIGN KEY(reviewed_by) REFERENCES scholar.profiles (id) ON DELETE SET NULL
);
-- next
CREATE INDEX ix_unit_questions ON scholar.question_unit_mappings (unit_id, review_status);
-- next
CREATE TABLE scholar.topics (
    unit_id UUID NOT NULL,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_topics PRIMARY KEY (id),
    CONSTRAINT uq_topics_unit_id_position UNIQUE (unit_id, position),
    CONSTRAINT uq_topics_id_unit_id UNIQUE (id, unit_id),
    CONSTRAINT ck_topics_label CHECK (position > 0 AND btrim(title) <> ''),
    CONSTRAINT fk_topics_unit_id FOREIGN KEY(unit_id) REFERENCES scholar.units (id)
);
-- next
CREATE TABLE scholar.document_chunks (
    document_version_id UUID NOT NULL,
    syllabus_version_id UUID NOT NULL,
    unit_id UUID,
    topic_id UUID,
    ordinal INTEGER NOT NULL,
    body TEXT NOT NULL,
    page_from INTEGER NOT NULL,
    page_to INTEGER NOT NULL,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_document_chunks PRIMARY KEY (id),
    CONSTRAINT uq_document_chunks_document_version_id_syllabus_version_4936 UNIQUE (document_version_id, syllabus_version_id, ordinal),
    CONSTRAINT fk_document_chunks_unit_id_syllabus_version_id FOREIGN KEY(unit_id, syllabus_version_id) REFERENCES scholar.units (id, syllabus_version_id),
    CONSTRAINT fk_document_chunks_topic_id_unit_id FOREIGN KEY(topic_id, unit_id) REFERENCES scholar.topics (id, unit_id),
    CONSTRAINT ck_document_chunks_topic_scope CHECK (topic_id IS NULL OR unit_id IS NOT NULL),
    CONSTRAINT fk_document_chunks_document_version_id_page_from FOREIGN KEY(document_version_id, page_from) REFERENCES scholar.document_pages (document_version_id, page_number),
    CONSTRAINT fk_document_chunks_document_version_id_page_to FOREIGN KEY(document_version_id, page_to) REFERENCES scholar.document_pages (document_version_id, page_number),
    CONSTRAINT ck_document_chunks_range CHECK (page_to >= page_from AND ordinal >= 0 AND btrim(body) <> ''),
    CONSTRAINT fk_document_chunks_syllabus_version_id FOREIGN KEY(syllabus_version_id) REFERENCES scholar.syllabus_versions (id)
);
-- next
CREATE INDEX ix_chunk_scope ON scholar.document_chunks (syllabus_version_id, unit_id, topic_id);
-- next
CREATE TABLE scholar.feedback (
    message_id UUID NOT NULL,
    rating SMALLINT NOT NULL,
    comment TEXT,
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_feedback PRIMARY KEY (id),
    CONSTRAINT ck_feedback_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT uq_feedback_message_id UNIQUE (message_id),
    CONSTRAINT fk_feedback_message_id FOREIGN KEY(message_id) REFERENCES scholar.messages (id) ON DELETE CASCADE
);
-- next
CREATE TABLE scholar.embeddings (
    chunk_id UUID NOT NULL,
    model_id UUID NOT NULL,
    dimensions INTEGER NOT NULL,
    embedding extensions.vector NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_embeddings PRIMARY KEY (chunk_id, model_id),
    CONSTRAINT fk_embeddings_model_id_dimensions FOREIGN KEY(model_id, dimensions) REFERENCES scholar.embedding_models (id, dimensions),
    CONSTRAINT ck_embeddings_dimensions CHECK (extensions.vector_dims(embedding) = dimensions),
    CONSTRAINT fk_embeddings_chunk_id FOREIGN KEY(chunk_id) REFERENCES scholar.document_chunks (id) ON DELETE CASCADE
);
-- next
CREATE INDEX ix_embeddings_model ON scholar.embeddings (model_id, dimensions);
