import uuid

from app.schemas.common import Out


class UserOut(Out):
    id: uuid.UUID
    email: str
    name: str
    chat_token_limit: int
    max_answer_tokens: int
