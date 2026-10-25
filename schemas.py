from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class Header(BaseModel):
    accept_language: Optional[str] = Field(None, alias="accept-language")
    user_agent: Optional[str] = Field(None, alias="user-agent")


# Struct de 11 campos dentro de la lista 'conversation'
class TurnStruct(BaseModel):
    content: Optional[str] = None
    country: Optional[str] = None
    hashed_ip: Optional[str] = None
    header: Optional[Header] = None
    language: Optional[str] = None
    redacted: Optional[bool] = False
    role: Optional[str] = None
    state: Optional[str] = None
    timestamp: Optional[datetime] = None
    toxic: Optional[bool] = False
    turn_identifier: Optional[int] = None


class CategoryScores(BaseModel):
    harassment: Optional[float] = None
    harassment_threatening: Optional[float] = Field(
        None, alias="harassment/threatening"
    )
    hate: Optional[float] = None
    hate_threatening: Optional[float] = Field(None, alias="hate/threatening")
    self_harm: Optional[float] = Field(None, alias="self-harm")
    self_harm_instructions: Optional[float] = Field(
        None, alias="self-harm/instructions"
    )
    self_harm_intent: Optional[float] = Field(None, alias="self-harm/intent")
    sexual: Optional[float] = None
    sexual_minors: Optional[float] = Field(None, alias="sexual/minors")
    violence: Optional[float] = None
    violence_graphic: Optional[float] = Field(None, alias="violence/graphic")


class ModerationCategories(BaseModel):
    harassment: Optional[bool] = None
    harassment_threatening: Optional[bool] = Field(
        None, alias="harassment/threatening"
    )
    hate: Optional[bool] = None
    hate_threatening: Optional[bool] = Field(None, alias="hate/threatening")
    self_harm: Optional[bool] = Field(None, alias="self-harm")
    self_harm_instructions: Optional[bool] = Field(
        None, alias="self-harm/instructions"
    )
    self_harm_intent: Optional[bool] = Field(None, alias="self-harm/intent")
    sexual: Optional[bool] = None
    sexual_minors: Optional[bool] = Field(None, alias="sexual/minors")
    violence: Optional[bool] = None
    violence_graphic: Optional[bool] = Field(None, alias="violence/graphic")


class OpenAiModeration(BaseModel):
    categories: Optional[ModerationCategories] = None
    category_scores: Optional[CategoryScores] = None
    flagged: Optional[bool] = False


class DetoxifyModeration(BaseModel):
    identity_attack: Optional[float] = None
    insult: Optional[float] = None
    obscene: Optional[float] = None
    severe_toxicity: Optional[float] = None
    sexual_explicit: Optional[float] = None
    threat: Optional[float] = None
    toxicity: Optional[float] = None


# --- Modelo Principal mapeado exactamente al Parquet ---


class ConversationRecord(BaseModel):
    id: int
    conversation_hash: Optional[str] = None
    model: Optional[str] = None
    timestamp: Optional[datetime] = None
    conversation: List[TurnStruct] = Field(default_factory=list)
    turn: Optional[int] = None
    language: Optional[str] = None
    openai_moderation: List[OpenAiModeration] = Field(default_factory=list)
    detoxify_moderation: List[DetoxifyModeration] = Field(default_factory=list)
    toxic: Optional[bool] = False
    redacted: Optional[bool] = False
    state: Optional[str] = None
    country: Optional[str] = None
    hashed_ip: Optional[str] = None
    header: Optional[Header] = None

    @property
    def verificacion_basica(self) -> bool:
        return not self.toxic and not self.redacted