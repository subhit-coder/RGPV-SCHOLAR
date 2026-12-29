"""Exercise private chat under real database roles and roll back every synthetic change."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.auth.provider import Identity
from app.db.migrate import require
from app.models.activity import Conversation, Message, UsageLog
from app.models.documents import DocumentChunk
from app.retrieval.evaluate import dataset

ROOT = "/v1/conversations"
HEADERS = {"X-Scholar-Client": "web"}


def measure_chat(
    conn: sa.Connection,
    client: TestClient,
    version: UUID,
    student: Identity,
    other: Identity,
    switch,
    withdraw,
) -> None:
    test = conn.begin_nested()
    step = 0
    try:

        def request(method, url, expected=200, body=None):
            nonlocal step
            step += 1
            response = client.request(method, url, json=body, headers=HEADERS)
            if response.status_code == 503:
                reason = response.json().get("detail")
                category = {
                    "Authentication service unavailable": "database",
                    "Context tokenizer unavailable": "context tokenizer",
                    "Answer generator unavailable": "generator",
                }.get(reason, "other")
                print("Chat dependency unavailable", category, flush=True)
            require(
                response.status_code == expected,
                f"chat_{step}_{method}_expected_{expected}_got_{response.status_code}",
            )
            require(response.headers["cache-control"] == "no-store", "chat_cache")
            if expected not in (200, 201):
                return None
            return response.json()

        create = dict(syllabus_version_id=str(version), title="Synthetic conversation")
        request("POST", ROOT, 404, create | dict(syllabus_version_id=str(uuid4())))
        chat = request("POST", ROOT, 201, create)
        target = chat["id"]
        url = ROOT + "/" + target
        history = url + "/messages"
        require(chat["revision"] == 0 and chat["available"], "chat_create")
        require(request("GET", ROOT)["items"] == [chat], "chat_listing")
        renamed = request("PATCH", url, body=dict(title="Private fixture", revision=0))
        require(renamed["revision"] == 1 and renamed["title"] == "Private fixture", "chat_rename")
        request("PATCH", url, 409, dict(title="Stale", revision=0))

        def turn(revision, text):
            return dict(
                conversation_id=target, turn_id=str(uuid4()), revision=revision, question=text
            )

        body = turn(1, dataset()["test"][8][1])
        first = request("POST", "/v1/chat", body=body)
        answer = first["turn"]["response"]["explanation"]
        require(
            not first["replayed"]
            and first["conversation"]["revision"] == 2
            and answer["status"] == "answered"
            and answer["citations"][0]["page_number"] == 6,
            "chat_citation",
        )
        retry = request("POST", "/v1/chat", body=body)
        require(retry["replayed"] and retry["turn"] == first["turn"], "chat_retry")
        request("POST", "/v1/chat", 409, body | dict(question="Different question"))
        request("POST", "/v1/chat", 409, turn(1, "Stale turn"))
        print(
            "Create, rename, verified page 6, stale revision and idempotent retry passed.",
            flush=True,
        )
        switch(other)
        require(not request("GET", ROOT)["items"], "chat_independent_list")
        request("GET", history, 404)
        request("PATCH", url, 404, dict(title="Other", revision=2))
        request("POST", "/v1/chat", 404, body)
        request("DELETE", url + "?revision=2", 404)
        switch(student)
        follow = turn(2, "Isko dobara samjhao")
        second = request("POST", "/v1/chat", body=follow)["turn"]
        require(
            second["context_turn_id"] == body["turn_id"]
            and 0 < second["history_tokens"] <= 128
            and second["response"]["explanation"]["citations"][0]["page_number"] == 6,
            "chat_follow_up",
        )
        newest = request("GET", history + "?limit=1")
        require(newest["turns"] == [second] and newest["next_before"] == 3, "chat_recent")
        require(request("GET", history + "?before=3")["turns"] == [first["turn"]], "chat_older")
        print(
            "Cross-user reads and writes denied. Follow-up and two history pages verified.",
            flush=True,
        )

        conn.exec_driver_sql("RESET ROLE")
        usage = (
            sa.select(sa.func.count())
            .select_from(UsageLog)
            .where(UsageLog.user_id == student.user_id, UsageLog.route == "answer")
        )
        messages = (
            sa.select(sa.func.count())
            .select_from(Message)
            .where(Message.conversation_id == UUID(target))
        )
        require(conn.scalar(messages) == 4 and conn.scalar(usage) == 2, "chat_message_pairs")
        changed = conn.begin_nested()
        try:
            modified = conn.execute(
                sa.update(DocumentChunk)
                .where(DocumentChunk.id == UUID(answer["citations"][0]["chunk_id"]))
                .values(body="Synthetic changed evidence.")
            )
            require(modified.rowcount == 1, "chat_synthetic_chunk")
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            require(
                all(
                    t["response"] is None and t["source_changed"]
                    for t in request("GET", history)["turns"]
                ),
                "chat_changed_quote",
            )
        finally:
            changed.rollback()
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(request("GET", history)["turns"][0] == second, "chat_quote_restored")
        print("Changed source suppressed. Restored quote verified.", flush=True)
        conn.exec_driver_sql("RESET ROLE")
        check = conn.begin_nested()
        try:
            conn.execute(
                sa.text("DELETE FROM auth.sessions WHERE id=:sid"), dict(sid=student.session_id)
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            request("GET", history, 401)
        finally:
            check.rollback()
        withdraw()
        hidden = request("GET", history)
        require(
            not hidden["conversation"]["available"]
            and all(t["response"] is None and t["source_changed"] for t in hidden["turns"]),
            "chat_withdrawal",
        )
        request("POST", "/v1/chat", 404, turn(3, "Explain keys"))
        request("DELETE", url + "?revision=2", 409)
        request("DELETE", url + "?revision=3", 204)
        request("GET", history, 404)
        conn.exec_driver_sql("RESET ROLE")
        require(conn.scalar(messages) == 0, "chat_cascade")
        print("Session revocation, hidden withdrawn answers and owner deletion passed.", flush=True)
    finally:
        test.rollback()
    conn.exec_driver_sql("RESET ROLE")
    require(
        not conn.scalar(sa.select(Conversation.id).where(Conversation.id == UUID(target)))
        and conn.scalar(messages) == 0
        and conn.scalar(usage) == 0,
        "chat_cleanup",
    )
    print("Chat fixture rollback confirmed.", flush=True)
