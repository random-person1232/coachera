from typing import Optional
from pydantic import BaseModel, Field

# Pragmatic email shape check — avoids pulling in the email-validator dependency
# while still rejecting obvious garbage. Real deliverability isn't verified
# (email confirmation is intentionally out of scope for now).
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterRequest(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=200)
    password: str = Field(min_length=8, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class CreatePlanRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=300)
    template: str = "weekly"


class AnswerItem(BaseModel):
    question_id: int
    option: Optional[str] = None
    other_text: Optional[str] = None


class SubmitAnswersRequest(BaseModel):
    answers: list[AnswerItem]


class TaskPatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    kind: Optional[str] = None
    resource_url: Optional[str] = None
    estimated_minutes: Optional[int] = None
    day_index: Optional[int] = Field(default=None, ge=0, le=6)
    completed: Optional[bool] = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: Optional[str] = None
    kind: str = "study"
    resource_url: Optional[str] = None
    estimated_minutes: Optional[int] = None
    day_index: int = Field(default=0, ge=0, le=6)


class OutlineWeek(BaseModel):
    theme: str = Field(min_length=1, max_length=120)


class OutlineRequest(BaseModel):
    """The learner's edited week-topic outline, submitted to start full
    generation. Order is the week order."""
    weeks: list[OutlineWeek] = Field(min_length=1, max_length=20)


class WeekPatch(BaseModel):
    theme: Optional[str] = None
    summary: Optional[str] = None


class WeekCreate(BaseModel):
    after_week: int = 0
    theme: str = Field(min_length=1, max_length=200)
    summary: Optional[str] = None


class ChatAttachment(BaseModel):
    url: str = Field(max_length=500)
    name: str = Field(max_length=200)
    kind: str = "file"  # image | audio | video | file


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=4000)
    attachment: Optional[ChatAttachment] = None


class QuizCompleteRequest(BaseModel):
    """Self-reported result the standalone quiz page sends when it retires."""
    score: int = Field(ge=0, le=100)
    total: int = Field(ge=0, le=100)
