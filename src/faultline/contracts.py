"""Model-output contract; no inference or verifier policy is implied."""
from dataclasses import dataclass, field, asdict


@dataclass(frozen=True)
class Diagnosis:
    top_service: str
    abstain: bool
    evidence_ids: list[str] = field(default_factory=list)
    explanation: str = ""
    unreliable_evidence: bool = False

    def __post_init__(self):
        if not isinstance(self.top_service, str) or not self.top_service.strip():
            raise ValueError("A top_service is required even when abstaining")
        if type(self.abstain) is not bool or type(self.unreliable_evidence) is not bool:
            raise ValueError("Decision flags must be booleans")
        if not isinstance(self.evidence_ids, list) or not all(isinstance(x, str) for x in self.evidence_ids):
            raise ValueError("evidence_ids must be a list of strings")
        if not isinstance(self.explanation, str):
            raise ValueError("explanation must be a string")

    def to_dict(self):
        return asdict(self)
