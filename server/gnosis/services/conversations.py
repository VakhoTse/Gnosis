from sqlalchemy.orm import Session

from gnosis.db.repositories import ConversationRepository, MemoryRepository
from gnosis.models import Conversation, Memory, Message


class ConversationNotFoundError(Exception):
    pass


def create_conversation(db: Session, title: str = "") -> Conversation:
    return ConversationRepository(db).create(title.strip())


def get_conversation(db: Session, conversation_id: str) -> Conversation:
    conversation = ConversationRepository(db).get(conversation_id)
    if conversation is None:
        raise ConversationNotFoundError
    return conversation


def conversation_history(
    db: Session, conversation_id: str
) -> tuple[Conversation, list[Message], list[Memory]]:
    conversation = get_conversation(db, conversation_id)
    messages = ConversationRepository(db).messages(conversation_id)
    summaries = MemoryRepository(db).entries(
        type="conversation_summary", conversation_id=conversation_id
    )
    return conversation, messages, summaries
