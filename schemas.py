from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field


# Clases para poder verificar y leer una fila del dataset
# Debido a que cada columna es un json podemos tratarlo de esta forma


class Header(BaseModel):
    accept_language: Optional[str] = Field(None, alias="accept-language")
    user_agent: Optional[str] = Field(None, alias="user-agent")

class Turn(BaseModel):
    content: str
    country: Optional[str] = None
    hashed_ip: Optional[str] = None
    header: Optional[Header] = None
    language: str
    redacted: bool
    role: str
    state: Optional[str] = None
    timestamp: Optional[datetime] = None
    toxic: bool
    turn_identifier: int

class CategoryScores(BaseModel):
    harassment: float
    harassment_threatening: float = Field(..., alias="harassment/threatening")
    hate: float
    hate_threatening: float = Field(..., alias="hate/threatening")
    self_harm: float = Field(..., alias="self-harm")
    self_harm_instructions: float = Field(..., alias="self-harm/instructions")
    self_harm_intent: float = Field(..., alias="self-harm/intent")
    sexual: float
    sexual_minors: float = Field(..., alias="sexual/minors")
    violence: float
    violence_graphic: float = Field(..., alias="violence/graphic")

class ModerationCategories(BaseModel):
    harassment: bool
    harassment_threatening: bool = Field(..., alias="harassment/threatening")
    hate: bool
    hate_threatening: bool = Field(..., alias="hate/threatening")
    self_harm: bool = Field(..., alias="self-harm")
    self_harm_instructions: bool = Field(..., alias="self-harm/instructions")
    self_harm_intent: bool = Field(..., alias="self-harm/intent")
    sexual: bool
    sexual_minors: bool = Field(..., alias="sexual/minors")
    violence: bool
    violence_graphic: bool = Field(..., alias="violence/graphic")

class ModerationResult(BaseModel):
    categories: ModerationCategories
    category_scores: CategoryScores
    flagged: bool

class ToxicityScores(BaseModel):
    identity_attack: float
    insult: float
    obscene: float
    severe_toxicity: float
    sexual_explicit: float
    threat: float
    toxicity: float

# Unificacion completa

class ConversationRecord(BaseModel):
    id: str = Field(..., description="ID principal de la fila")
    model_name: str
    created_at: datetime
    turns: List[Turn]
    turn_count: int
    detected_language: str
    moderation_results: List[ModerationResult]
    toxicity_results: List[ToxicityScores]
    is_flagged: bool
    is_toxic: bool
    state: Optional[str] = None
    country: Optional[str] = None
    hashed_ip: Optional[str] = None
    header: Optional[Header] = None
    
    @property
    def verificacion_basica(self) -> bool:
        """
        Devuelve True si la conversación cumple los criterios de verificación.
        Modifica las condiciones según las reglas de tu dataset.
        """

        return not self.is_flagged and not self.is_toxic