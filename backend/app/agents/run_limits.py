"""
Execution limits (max steps, timeout, token budget) for CampaignPilot agent runs.

Role in the system : Prevents runaway tool-calling loops and excessive API spend.
Read this after    : backend/app/config.py
Key functions      : RunLimits, RunLimitExceeded, RunTracker
Design notes       : Centralizes step, wall-clock, and token enforcement in one explicit
                     tracker checked before every model/tool turn inside the LangGraph loop.
"""

import time
from dataclasses import dataclass, field

from app.config import Settings, get_settings


class RunLimitExceeded(RuntimeError):
    """Raised when an agent run hits its step, timeout, or token budget limit."""

    def __init__(self, reason: str, limit_type: str) -> None:
        super().__init__(reason)
        self.limit_type = limit_type


@dataclass(frozen=True)
class RunLimits:
    """Immutable resource caps for a single agent run."""

    max_steps: int
    timeout_seconds: float
    max_tokens: int

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "RunLimits":
        """Build RunLimits from application Settings."""
        cfg = settings or get_settings()
        return cls(
            max_steps=cfg.agent_max_steps,
            timeout_seconds=float(cfg.agent_timeout_seconds),
            max_tokens=cfg.agent_max_tokens,
        )


@dataclass
class RunTracker:
    """Tracks elapsed time, step count, and token usage during one agent run."""

    limits: RunLimits
    started_at: float = field(default_factory=time.monotonic)
    steps: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def elapsed_ms(self) -> int:
        """Return elapsed wall-clock time in milliseconds."""
        return int((time.monotonic() - self.started_at) * 1000)

    def check_before_step(self) -> None:
        """Verify step count, timeout, and token caps have not been exceeded."""
        if self.steps >= self.limits.max_steps:
            raise RunLimitExceeded(
                f"Agent exceeded max steps ({self.limits.max_steps}).",
                limit_type="max_steps",
            )
        if (time.monotonic() - self.started_at) > self.limits.timeout_seconds:
            raise RunLimitExceeded(
                f"Agent exceeded timeout ({self.limits.timeout_seconds:.1f}s).",
                limit_type="timeout",
            )
        if (self.prompt_tokens + self.completion_tokens) > self.limits.max_tokens:
            raise RunLimitExceeded(
                f"Agent exceeded token cap ({self.limits.max_tokens}).",
                limit_type="max_tokens",
            )

    def record_step(self, prompt_tokens: int, completion_tokens: int) -> None:
        """Increment step counter and accumulate token counts after a model turn."""
        self.steps += 1
        self.prompt_tokens += max(0, prompt_tokens)
        self.completion_tokens += max(0, completion_tokens)
