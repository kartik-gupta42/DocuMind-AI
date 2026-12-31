from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.db.session import database_engine, sessions
from app.main import create_app
from app.models import (
    AuditLog,
    Base,
    Conversation,
    Document,
    DocumentChunk,
    DocumentPage,
    Embedding,
    ExtractedEntity,
    Message,
    ProcessingJob,
    User,
)
from app.models.vectors import DIMENSIONS
from app.repositories.embeddings import nearest

pytestmark = pytest.mark.postgres


@pytest.fixture
def runtime(cluster):
    engine = database_engine(cluster)
    try:
        yield engine
    finally:
        engine.dispose()


def verify_schema(engine):
    inspector = inspect(engine)
    assert inspector.default_schema_name == "documind"
    assert set(inspector.get_table_names()) == set(Base.metadata.tables) | {
        "alembic_version"
    }
    for name, table in Base.metadata.tables.items():
        assert inspector.get_pk_constraint(name)["constrained_columns"] == ["id"]
        assert {c["name"] for c in inspector.get_columns(name)} == set(
            table.columns.keys()
        )
        assert {fk["name"] for fk in inspector.get_foreign_keys(name)} == {
            fk.name for fk in table.foreign_key_constraints
        }
        assert {i.name for i in table.indexes} <= {
            i["name"] for i in inspector.get_indexes(name)
        }
        assert {c["name"] for c in inspector.get_check_constraints(name)} == {
            c.name
            for c in table.constraints
            if c.__class__.__name__ == "CheckConstraint"
        }
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0010"
        assert conn.scalar(text("SELECT current_user")) == "documind_user"
        assert conn.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname='vector'")
        )
        assert "USING hnsw (embedding vector_cosine_ops)" in conn.scalar(
            text(
                "SELECT indexdef FROM pg_indexes WHERE schemaname='documind' AND indexname='ix_embeddings_cosine'"
            )
        )
        assert not conn.scalar(text("SELECT has_schema_privilege('documind','CREATE')"))
        assert not conn.scalar(
            text("SELECT has_table_privilege('audit_logs','DELETE')")
        )
        assert not conn.scalar(
            text("SELECT has_table_privilege('alembic_version','UPDATE')")
        )


def test_schema_and_privileges(runtime):
    verify_schema(runtime)
    with pytest.raises(ProgrammingError), runtime.begin() as c:
        c.execute(text("CREATE TABLE denied(id integer)"))


def vector(i):
    return [float(n == i) for n in range(DIMENSIONS)]


def sample_user():
    return User(
        email=f"{uuid4().hex}@example.invalid",
        display_name="Integration test",
        password_hash="disabled",
    )


def sample_document():
    doc = Document(
        filename="test.pdf",
        sha256=uuid4().hex + uuid4().hex,
        storage_key=uuid4().hex,
        media_type="application/pdf",
        size_bytes=100,
    )
    doc.jobs.append(ProcessingJob(kind="extract"))
    for i in range(2):
        body = "नमस्ते Delhi"
        page = DocumentPage(content=body, page_number=i + 1)
        doc.pages.append(page)
        page.entities.append(
            ExtractedEntity(
                label="location",
                value="Delhi",
                start_offset=7,
                end_offset=12,
                confidence=0.9,
            )
        )
        chunk = DocumentChunk(
            content=body, position=0, start_offset=0, end_offset=len(body)
        )
        page.chunks.append(chunk)
        chunk.embeddings.append(
            Embedding(model_name="fixture", revision="v1", embedding=vector(i))
        )
    return doc


def exercise(session: Session):
    owner = sample_user()
    other = sample_user()
    doc = sample_document()
    owner.documents.append(doc)
    other.documents.append(sample_document())
    conversation = Conversation(
        title="Test", messages=[Message(role="user", position=0, content="Hello")]
    )
    owner.conversations.append(conversation)
    event = AuditLog(actor=owner, action="test", target_type="document", success=True)
    session.add_all([owner, other, event])
    session.flush()
    user_id, doc_id, log_id = owner.id, doc.id, event.id
    vector_id = doc.pages[0].chunks[0].embeddings[0].id
    chat_id = conversation.id
    session.expunge_all()
    doc = session.get(Document, doc_id)
    assert doc.pages[0].entities[0].value == "Delhi"
    assert doc.jobs[0].status == "pending"
    assert doc.owner.conversations[0].messages[0].content == "Hello"
    doc.status = "ready"
    session.flush()
    session.refresh(doc)
    assert doc.status == "ready"
    assert list(session.get(Embedding, vector_id).embedding) == vector(0)
    hits = nearest(
        session, owner_id=user_id, model_name="fixture", revision="v1", vector=vector(0)
    )
    assert [h.page_number for h in hits] == [1, 2]
    assert [h.distance for h in hits] == pytest.approx([0, 1])
    assert not nearest(
        session, owner_id=user_id, model_name="fixture", revision="v2", vector=vector(0)
    )
    session.expunge_all()
    session.delete(session.get(User, user_id))
    session.flush()
    assert session.get(Document, doc_id) is None
    assert session.get(Embedding, vector_id) is None
    assert session.get(Conversation, chat_id) is None
    assert session.get(AuditLog, log_id).actor_id is None


def test_crud_cascades_and_vectors(runtime):
    with Session(runtime) as session:
        exercise(session)
        session.rollback()


def test_transaction_commit_and_rollback(runtime):
    factory = sessions(runtime)
    user = sample_user()
    with factory.begin() as session:
        session.add(user)
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.get(User, user.id).display_name = "should roll back"
        duplicate = sample_user()
        duplicate.email = user.email
        session.add(duplicate)
    with factory.begin() as session:
        assert session.get(User, user.id).display_name == "Integration test"
        session.delete(session.get(User, user.id))


def test_page_and_foreign_keys(runtime):
    with pytest.raises(IntegrityError), runtime.begin() as conn:
        conn.execute(
            DocumentPage.__table__.insert().values(
                document_id=uuid4(), content="missing", page_number=1
            )
        )
    with pytest.raises(IntegrityError), sessions(runtime).begin() as session:
        user = sample_user()
        doc = sample_document()
        doc.pages[0].page_number = 0
        user.documents.append(doc)
        session.add(user)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_readiness_and_outage(cluster):
    for settings, status in [
        (cluster, 200),
        (cluster.model_copy(update={"db_name": "missing_database"}), 503),
    ]:
        app = create_app(settings)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://localhost"
            ) as client,
        ):
            assert (await client.get("/api/v1/health")).status_code == 200
            response = await client.get("/api/v1/health/database")
            assert response.status_code == status
            assert "missing_database" not in response.text
            assert "documind_user" not in response.text
