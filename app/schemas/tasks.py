from pydantic import BaseModel, Field


class TaskCreateInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    status: str = Field(default="open")
