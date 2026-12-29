"""Request and response shapes for the HTTP API."""

from typing import Literal

from pydantic import Field, BaseModel


MAX_QUESTION_LENGTH = 500


class EventIn(BaseModel):
    """An event sent by a browser or any other HTTP client."""

    kind: Literal["hat_placed", "hat_removed", "question", "reset", "mode_selected"]
    value: str = Field("", max_length=MAX_QUESTION_LENGTH)


class ActionOut(BaseModel):
    """One thing for the robot (or its drawing) to do."""

    kind: str
    value: str | int | float


class StatusOut(BaseModel):
    """A session's memory."""

    mode: str
    active_hat: str
    active_persona: str
    responsibilities: list[str]
    hat_history: list[str]
    switch_count: int
    fatigue_level: int
    finale_delivered: bool
    threshold: int


class ResultOut(BaseModel):
    """What one event did: the actions to play and the status afterwards."""

    event_id: str
    session_id: str
    kind: str
    actions: list[ActionOut]
    message: str | None
    status: StatusOut


class HatOut(BaseModel):
    """One hat from a mode's wardrobe."""

    persona: str
    capabilities: list[str] = []
    greeting: str = ""


class ModeOut(BaseModel):
    """One demo mode and its hats."""

    title: str
    rules: str
    hats: dict[str, HatOut]


class HatsOut(BaseModel):
    """Everything the UI needs to draw itself."""

    modes: dict[str, ModeOut]
    default_mode: str
    voice: bool  # whether the server can supply spoken clips for the page to play
    threshold: int
    postures: list[str]
    default_session: str | None
