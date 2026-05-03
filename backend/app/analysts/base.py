import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.llm.router import LLMRouter


@dataclass
class AnalystOutput:
    analyst_type: str
    bias: str
    confidence: float
    key_points: list[str]
    data_summary: dict
    raw_response: str


class BaseAnalyst(ABC):
    def __init__(self, router: LLMRouter) -> None:
        self.router = router

    @abstractmethod
    async def analyze(self, context: dict) -> AnalystOutput:
        pass

    def _parse_json_response(self, response: str) -> dict:
        # Strip optional markdown code fences that some models emit
        cleaned = re.sub(r"```(?:json)?\s*([\s\S]*?)```", r"\1", response).strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # Last resort: find the first {...} block inside the raw response
            match = re.search(r"\{[\s\S]*\}", response)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass

        raise ValueError(f"Could not parse JSON from LLM response: {response[:200]!r}")
