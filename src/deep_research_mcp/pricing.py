"""Rough cost estimator for Deep Research tasks.

Numbers match Google's published per-task ballparks as of April 2026:
- Deep Research       ~$1.00 - $3.00  per task
- Deep Research Max   ~$3.00 - $7.00  per task

We don't have per-run token counts from the API in a stable shape yet, so we
return the published range. If/when the API surfaces usage, swap this out.
"""

from dataclasses import dataclass


@dataclass
class CostEstimate:
    mode: str
    low_usd: float
    high_usd: float

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "estimated_cost_usd_low": self.low_usd,
            "estimated_cost_usd_high": self.high_usd,
            "note": (
                "Ballpark from Google's Deep Research docs. Actual cost depends "
                "on tokens, cache hits, and tool calls in the agentic loop."
            ),
        }


def estimate(mode: str) -> CostEstimate:
    if mode == "max":
        return CostEstimate("max", 3.0, 7.0)
    return CostEstimate("fast", 1.0, 3.0)
