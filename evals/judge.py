"""Independent LLM judge (fresh instance, never the agent's own session).

Self-review in the same context tends to confirm its own choices; a separate call
with only the deliverable and the rubric does not.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from harness.llm import LLMClient

PROMPT = Path(__file__).parent / "prompts" / "judge.md"


class CriterionVerdict(BaseModel):
    criterion: str
    passed: bool
    evidence: str | None = Field(description="Verbatim quote from the deliverable that satisfies the criterion, or null.")
    reasoning: str


class JudgeVerdict(BaseModel):
    criteria: list[CriterionVerdict]

    @property
    def score(self) -> float:
        if not self.criteria:
            return 0.0
        # A pass without quoted evidence does not count (guards against unsupported passes).
        return sum(1 for c in self.criteria if c.passed and c.evidence) / len(self.criteria)


def judge(deliverable: str, rubric: list[str], llm: LLMClient) -> JudgeVerdict:
    criteria = "\n".join(f"{i}. {c}" for i, c in enumerate(rubric, 1))
    user = f"<rubric>\n{criteria}\n</rubric>\n\n<deliverable>\n{deliverable}\n</deliverable>"
    return llm.parse(system=PROMPT.read_text(), user=user, output_model=JudgeVerdict)
