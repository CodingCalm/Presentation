"""Report schema.

A single Pydantic model so every analysis returns the *same fields every time*.
Gemini is told to fill exactly this shape (structured JSON output).
"""

from pydantic import BaseModel, Field


class FillerWord(BaseModel):
    word: str = Field(description="The filler word, e.g. 'ehm', 'liksom', 'typ'.")
    count: int = Field(description="How many times it was used.")
    times: list[str] = Field(
        description="Timestamps in MM:SS, one for each time the word was said. "
        "The length should match count."
    )


class Moment(BaseModel):
    time: str = Field(description="Timestamp in MM:SS from the start of the recording.")
    comment: str = Field(description="What happened at this moment and why it matters.")


class Report(BaseModel):
    summary: str = Field(description="A few sentences summarising the presentation.")
    structure: str = Field(description="How well the talk was structured (intro, body, conclusion).")
    strengths: list[str] = Field(description="Exactly 3 strengths.")
    improvements: list[str] = Field(description="Exactly 3 concrete things to improve.")
    filler_words: list[FillerWord] = Field(description="Filler words detected and their counts.")
    pace: str = Field(description="Speaking pace: too fast / good / too slow, with a short note.")
    tone: str = Field(description="Tone and energy: monotone / varied / engaging, with a short note.")
    moments: list[Moment] = Field(description="Notable moments (good or bad) with timestamps.")
    score: int = Field(ge=1, le=10, description="Overall score from 1 to 10.")
