from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    IMPORTANT = "important"
    CRITICAL = "critical"


def requires_confirmation(risk: RiskLevel) -> bool:
    """Conservative default: confirm every action above low risk."""
    return risk in {RiskLevel.IMPORTANT, RiskLevel.CRITICAL}
