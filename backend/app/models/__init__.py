"""Relational models registered with Alembic."""

from app.models.accounts import AuditLog, AuthSession, User
from app.models.base import Base
from app.models.chat import Conversation, Message
from app.models.documents import (
    Document,
    DocumentChunk,
    DocumentPage,
    ExtractedEntity,
    ProcessingJob,
)
from app.models.graph import GraphEntity, GraphMention, GraphRelationship
from app.models.report import Report
from app.models.vectors import Embedding

__all__ = [
    "AuditLog",
    "AuthSession",
    "Base",
    "Conversation",
    "Document",
    "DocumentChunk",
    "DocumentPage",
    "Embedding",
    "ExtractedEntity",
    "GraphEntity",
    "GraphMention",
    "GraphRelationship",
    "Message",
    "ProcessingJob",
    "Report",
    "User",
]
