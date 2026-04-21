"""Thin wrapper around google-genai's Interactions API for Deep Research."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Iterable

from google import genai


FAST_AGENT = "deep-research-preview-04-2026"
MAX_AGENT = "deep-research-max-preview-04-2026"


def _agent_for(mode: str) -> str:
    return MAX_AGENT if mode == "max" else FAST_AGENT


@dataclass
class ResearchResult:
    interaction_id: str
    status: str
    report_markdown: str
    sources: list[dict[str, Any]]
    images: list[dict[str, Any]]
    error: str | None = None

    def as_dict(self) -> dict:
        return {
            "interaction_id": self.interaction_id,
            "status": self.status,
            "report_markdown": self.report_markdown,
            "sources": self.sources,
            "images": self.images,
            "error": self.error,
        }


class DeepResearchClient:
    def __init__(
        self,
        api_key: str | None = None,
        poll_interval: int = 10,
        max_wait: int = 1500,
    ):
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Deep Research requires a paid-tier key."
            )
        self._client = genai.Client(api_key=key)
        self.poll_interval = poll_interval
        self.max_wait = max_wait

    def start(
        self,
        query: str,
        mode: str = "fast",
        extra_tools: list[dict] | None = None,
        mcp_servers: list[dict] | None = None,
        visualization: str = "auto",
        thinking_summaries: str = "none",
        collaborative_planning: bool = False,
        previous_interaction_id: str | None = None,
    ) -> str:
        """Kick off a research task and return the interaction id."""
        tools: list[dict] = []
        if extra_tools:
            tools.extend(extra_tools)
        if mcp_servers:
            for server in mcp_servers:
                entry = {"type": "mcp_server", **server}
                tools.append(entry)

        kwargs: dict[str, Any] = {
            "agent": _agent_for(mode),
            "input": query,
            "background": True,
            "agent_config": {
                "type": "deep-research",
                "thinking_summaries": thinking_summaries,
                "visualization": visualization,
                "collaborative_planning": collaborative_planning,
            },
        }
        if tools:
            kwargs["tools"] = tools
        if previous_interaction_id:
            kwargs["previous_interaction_id"] = previous_interaction_id

        interaction = self._client.interactions.create(**kwargs)
        return interaction.id

    def get(self, interaction_id: str) -> ResearchResult:
        """Fetch current state of an interaction. Non-blocking."""
        interaction = self._client.interactions.get(interaction_id)
        return _to_result(interaction)

    def wait(self, interaction_id: str) -> ResearchResult:
        """Block until interaction completes, fails, or times out."""
        deadline = time.monotonic() + self.max_wait
        while True:
            result = self.get(interaction_id)
            if result.status in ("completed", "failed"):
                return result
            if time.monotonic() >= deadline:
                result.status = "timeout"
                result.error = (
                    f"Polling exceeded max_wait={self.max_wait}s. "
                    f"The task is still running; retrieve it later with "
                    f"research_status(interaction_id='{interaction_id}')."
                )
                return result
            time.sleep(self.poll_interval)

    def run(
        self,
        query: str,
        mode: str = "fast",
        **kwargs: Any,
    ) -> ResearchResult:
        """Start a task and block until it finishes (or max_wait elapses)."""
        interaction_id = self.start(query=query, mode=mode, **kwargs)
        return self.wait(interaction_id)


def _to_result(interaction: Any) -> ResearchResult:
    outputs: Iterable[Any] = getattr(interaction, "outputs", None) or []
    text_parts: list[str] = []
    sources: list[dict] = []
    images: list[dict] = []

    for out in outputs:
        out_type = getattr(out, "type", None)
        if out_type == "text":
            text = getattr(out, "text", None)
            if text:
                text_parts.append(text)
            # Citations / grounding metadata can hang off outputs in various shapes;
            # try a couple of common ones.
            citations = getattr(out, "citations", None) or []
            for c in citations:
                sources.append(
                    {
                        "title": getattr(c, "title", None),
                        "uri": getattr(c, "uri", None) or getattr(c, "url", None),
                        "snippet": getattr(c, "snippet", None),
                    }
                )
        elif out_type == "image":
            images.append(
                {
                    "mime_type": getattr(out, "mime_type", "image/png"),
                    "data_base64": getattr(out, "data", None),
                }
            )

    return ResearchResult(
        interaction_id=getattr(interaction, "id", ""),
        status=getattr(interaction, "status", "unknown"),
        report_markdown="\n\n".join(text_parts).strip(),
        sources=sources,
        images=images,
        error=getattr(interaction, "error", None),
    )
