from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class TimelineEvent(BaseModel):
    time: str = Field(description="Time or relative offset, e.g. '14:32' or 'T+5min'")
    event: str = Field(description="What happened")


class ActionItem(BaseModel):
    what: str = Field(description="What needs to be done")
    owner: str = Field(description="Who is responsible, or 'TBD'")
    priority: str = Field(description="high | medium | low")


class PostMortem(BaseModel):
    title: str = Field(description="Short incident title")
    severity: str = Field(description="P1 | P2 | P3 | P4")
    summary: str = Field(description="2-3 sentence plain-English summary")
    timeline: list[TimelineEvent] = Field(description="Ordered list of events")
    root_cause: str = Field(description="The actual root cause, not symptoms")
    contributing_factors: list[str] = Field(description="Things that made it worse or allowed it to happen")
    impact: str = Field(description="Who/what was affected and for how long")
    resolution: str = Field(description="How the incident was resolved")
    action_items: list[ActionItem] = Field(description="Follow-up tasks to prevent recurrence")
    lessons_learned: list[str] = Field(description="Key takeaways for the team")


class PostMortemRecord(PostMortem):
    """PostMortem with DB metadata attached."""
    id: int
    created_at: datetime
    raw_notes: str
    md_path: Optional[str] = None
    json_path: Optional[str] = None