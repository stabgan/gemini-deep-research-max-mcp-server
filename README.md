# deep-research-mcp

An MCP server that exposes Google's Gemini Deep Research agents as tools,
intended as an alternative to Firecrawl's MCP server for web research.

Tools:

| Tool | Purpose | Cost (ballpark) |
| --- | --- | --- |
| `deep_research` | Cited, synthesized web report. `mode="fast"` or `"max"`. | $1-3 (fast) / $3-7 (max) |
| `deep_research_max` | Shortcut for Max mode. | $3-7 |
| `scrape_url` | Summarize a single URL with citations. | $1-3 |
| `start_research` | Kick off a task in background, returns an id. | deferred |
| `research_status` | Poll a task started with `start_research`. | free |

Backed by Google's Interactions API and the Deep Research preview agents
(`deep-research-preview-04-2026`, `deep-research-max-preview-04-2026`).

## Requirements

- Python 3.10+
- A paid-tier Gemini API key (Deep Research is not on the free tier)
- `uv` recommended for running via `uvx`

## Install / run locally

```bash
cd mcp-deep-research
uv venv
uv pip install -e .
export GEMINI_API_KEY=your-paid-tier-key
deep-research-mcp
```

Or with uvx (no venv needed once published):

```bash
GEMINI_API_KEY=... uvx --from ./mcp-deep-research deep-research-mcp
```

## Wire into Kiro

Add to `.kiro/settings/mcp.json` (workspace) or `~/.kiro/settings/mcp.json` (global):

```json
{
  "mcpServers": {
    "deep-research": {
      "command": "uvx",
      "args": ["--from", "./mcp-deep-research", "deep-research-mcp"],
      "env": {
        "GEMINI_API_KEY": "your-paid-tier-key",
        "DEEP_RESEARCH_DEFAULT_MODE": "fast",
        "DEEP_RESEARCH_POLL_INTERVAL": "10",
        "DEEP_RESEARCH_MAX_WAIT": "1500"
      },
      "disabled": false,
      "autoApprove": ["research_status"]
    }
  }
}
```

Keep `deep_research` and `deep_research_max` *out* of `autoApprove` — every
call costs real money. You want the manual click.

## Firecrawl mapping

| Firecrawl tool | Closest here | Notes |
| --- | --- | --- |
| `firecrawl_search` | `deep_research` mode=fast | Returns a report, not a list of pages |
| `firecrawl_scrape` | `scrape_url` | Synthesized summary, not raw HTML |
| `firecrawl_deep_research` | `deep_research_max` | Max does deeper synthesis |
| `firecrawl_crawl` | n/a | Deep Research doesn't crawl sites exhaustively |
| `firecrawl_map` | n/a | No sitemap mapping |

If you actually need raw HTML/markdown of pages or sitemap crawling, keep
Firecrawl. Use this server when you want the agent to read, reason, and cite.

## Notes on cost

Google's published per-task estimates (April 2026):

- Deep Research: ~$1.00 – $3.00
- Deep Research Max: ~$3.00 – $7.00

The server returns a `cost_estimate` block in every response so you can track
rough spend. Actual cost depends on tokens, cache hits, and tool calls in the
agentic loop.

## Env vars

| Var | Default | Meaning |
| --- | --- | --- |
| `GEMINI_API_KEY` | — | Required. Paid-tier key. |
| `DEEP_RESEARCH_DEFAULT_MODE` | `fast` | `fast` or `max` |
| `DEEP_RESEARCH_POLL_INTERVAL` | `10` | Seconds between polls |
| `DEEP_RESEARCH_MAX_WAIT` | `1500` | Max seconds to block on one task |

## Limitations

- Streaming isn't exposed as an MCP tool yet (MCP tools return once). Start/status lets you approximate async behavior.
- Citations come from `outputs[].citations` when present; some responses surface sources only in the markdown text.
- Remote MCP servers passed via `mcp_servers` are forwarded to Gemini; the Gemini agent calls them, not this server.
