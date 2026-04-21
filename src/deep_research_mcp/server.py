"""MCP server exposing Gemini Deep Research as web-research tools.

Designed as an alternative to Firecrawl's MCP server for research workflows.
Tools map roughly as:
  firecrawl.deep_research  -> deep_research / deep_research_max
  firecrawl.scrape         -> scrape_url (via url_context grounding)
  firecrawl.search         -> deep_research with mode="fast"
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from .client import DeepResearchClient, ResearchResult
from .pricing import estimate


_DEFAULT_MODE = os.environ.get("DEEP_RESEARCH_DEFAULT_MODE", "fast").lower()
_POLL_INTERVAL = int(os.environ.get("DEEP_RESEARCH_POLL_INTERVAL", "10"))
_MAX_WAIT = int(os.environ.get("DEEP_RESEARCH_MAX_WAIT", "1500"))


mcp = FastMCP("deep-research")

_client: DeepResearchClient | None = None


def _get_client() -> DeepResearchClient:
    global _client
    if _client is None:
        _client = DeepResearchClient(
            poll_interval=_POLL_INTERVAL, max_wait=_MAX_WAIT
        )
    return _client


def _format_result(result: ResearchResult, mode: str) -> dict[str, Any]:
    payload = result.as_dict()
    payload["cost_estimate"] = estimate(mode).as_dict()
    return payload


async def _run_blocking(
    query: str,
    mode: str,
    urls: list[str] | None = None,
    mcp_servers: list[dict] | None = None,
    visualization: str = "auto",
    collaborative_planning: bool = False,
) -> dict[str, Any]:
    client = _get_client()
    extra_tools: list[dict] = []
    # Always include Google Search + URL Context for web research.
    extra_tools.append({"type": "google_search"})
    extra_tools.append({"type": "url_context"})
    extra_tools.append({"type": "code_execution"})

    prompt = query
    if urls:
        bullet_list = "\n".join(f"- {u}" for u in urls)
        prompt = (
            f"{query}\n\nBase the research on these URLs as primary sources:\n{bullet_list}"
        )

    result = await asyncio.to_thread(
        client.run,
        prompt,
        mode=mode,
        extra_tools=extra_tools,
        mcp_servers=mcp_servers,
        visualization=visualization,
        collaborative_planning=collaborative_planning,
    )
    return _format_result(result, mode)


@mcp.tool()
async def deep_research(
    query: str,
    mode: str | None = None,
    urls: list[str] | None = None,
    mcp_servers: list[dict] | None = None,
    visualization: str = "auto",
    collaborative_planning: bool = False,
) -> str:
    """Run a cited, synthesized web research report via Gemini Deep Research.

    Args:
        query: The research question. Be specific; include desired structure.
        mode: "fast" (~$1-3, minutes) or "max" (~$3-7, longer, more thorough).
              Defaults to DEEP_RESEARCH_DEFAULT_MODE env or "fast".
        urls: Optional list of URLs to anchor the research to.
        mcp_servers: Optional remote MCP servers the agent may call. Each item:
            {"name": str, "url": str, "headers": {...}, "allowed_tools": [...]}
        visualization: "auto" to allow charts/images, "off" to disable.
        collaborative_planning: If true, returns a plan for review instead of a
            full report. Approve later via a follow-up call using previous_id.

    Returns:
        JSON string with report_markdown, sources, images, status, cost estimate.
    """
    chosen = (mode or _DEFAULT_MODE).lower()
    if chosen not in ("fast", "max"):
        chosen = "fast"
    payload = await _run_blocking(
        query=query,
        mode=chosen,
        urls=urls,
        mcp_servers=mcp_servers,
        visualization=visualization,
        collaborative_planning=collaborative_planning,
    )
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
async def deep_research_max(
    query: str,
    urls: list[str] | None = None,
    mcp_servers: list[dict] | None = None,
    visualization: str = "auto",
) -> str:
    """Exhaustive research (Deep Research Max). ~$3-7 per task, several minutes.

    Best for due diligence, competitive landscapes, lit reviews.
    """
    payload = await _run_blocking(
        query=query,
        mode="max",
        urls=urls,
        mcp_servers=mcp_servers,
        visualization=visualization,
    )
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
async def scrape_url(
    url: str,
    question: str | None = None,
) -> str:
    """Read a single URL and produce a cited summary. Firecrawl scrape alternative.

    Uses Deep Research (fast mode) grounded via URL Context. Not a raw HTML
    scraper; returns a synthesized, cited answer/summary.
    """
    q = question or f"Summarize the key content of {url} with citations."
    payload = await _run_blocking(
        query=q,
        mode="fast",
        urls=[url],
        visualization="off",
    )
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
async def start_research(
    query: str,
    mode: str | None = None,
    urls: list[str] | None = None,
    mcp_servers: list[dict] | None = None,
) -> str:
    """Start a research task in the background and return its interaction_id.

    Pair with research_status to poll. Good for Max-mode jobs you don't want
    to block on.
    """
    chosen = (mode or _DEFAULT_MODE).lower()
    if chosen not in ("fast", "max"):
        chosen = "fast"
    client = _get_client()
    extra_tools = [
        {"type": "google_search"},
        {"type": "url_context"},
        {"type": "code_execution"},
    ]
    prompt = query
    if urls:
        bullet_list = "\n".join(f"- {u}" for u in urls)
        prompt = f"{query}\n\nBase the research on:\n{bullet_list}"
    interaction_id = await asyncio.to_thread(
        client.start,
        prompt,
        chosen,
        extra_tools,
        mcp_servers,
    )
    return json.dumps(
        {
            "interaction_id": interaction_id,
            "mode": chosen,
            "cost_estimate": estimate(chosen).as_dict(),
        },
        indent=2,
    )


@mcp.tool()
async def research_status(interaction_id: str) -> str:
    """Check the current status of a research task started with start_research."""
    client = _get_client()
    result = await asyncio.to_thread(client.get, interaction_id)
    return json.dumps(result.as_dict(), ensure_ascii=False, indent=2)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
