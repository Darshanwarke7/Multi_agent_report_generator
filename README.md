# Multi-Agent Research & Report Generator

A 3-agent pipeline that takes any topic, researches it on the web, condenses the
findings, and writes a polished Markdown report — with a live dashboard to
watch the agents work and a history of past reports.

```
User topic
    │
    ▼
[Researcher Agent]   → plans search queries, runs web searches, collects raw findings + sources
    │
    ▼
[Summarizer Agent]   → dedupes/condenses raw findings into 5-8 clear insights
    │
    ▼
[Report Writer Agent] → formats insights into a structured Markdown report
    │
    ▼
Final report (shown in dashboard, saved to history, downloadable as .md)
```

## Why this project matters (for interviews)

- **Agent orchestration** — each agent has a distinct responsibility and system
  prompt; data is deliberately handed off between them rather than one giant
  prompt doing everything.
- **Observability** — every step is logged (`RunLogger`), so you can point to
  exactly which agent produced what, and debug failures agent-by-agent.
- **Error handling** — each LLM API call has retry logic (`AgentError`,
  `MAX_RETRIES`), and the pipeline fails loudly with a clear message rather
  than silently returning garbage.
- **Cost/usage awareness** — token usage is tracked per agent and shown per
  report (this runs on Groq's free tier, so cost is $0, but the same tracking
  code works unchanged if you swap in a paid model later) — the kind of
  production thinking that's rare in fresher-level projects.
- **Real web search** — the Researcher agent doesn't hallucinate facts; it
  actually searches the web (via DuckDuckGo) and grounds the report in real
  sources, which are cited at the end of every report.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Get a **free** Groq API key from https://console.groq.com/keys
   (sign up, no credit card needed — Groq's free tier gives generous daily
   rate limits and runs Llama 3.3 70B at very high speed on their LPU chips)

3. Copy `.env.example` to `.env` and add your key:
   ```bash
   cp .env.example .env
   # then edit .env and paste your key
   ```

4. Run the dashboard:
   ```bash
   python app.py
   ```
   Open http://localhost:5000 in your browser.

## A note on Groq's free tier

Groq's free tier is genuinely free, but has rate limits (requests/minute and
tokens/minute — check current limits at https://console.groq.com/settings/limits).
If you hit a rate-limit error, the built-in retry logic will wait and retry
automatically. For heavy testing, spacing out report generations by a few
seconds avoids most limit issues.

## Usage

- **Dashboard**: enter any topic, watch the 3 agents work live, get a
  formatted report with sources, token usage, and estimated cost. Every
  report is saved automatically and shown in the History list below.
- **Terminal (no UI)**: for quick testing without Flask:
  ```bash
  python agents.py "Impact of AI agents on enterprise IT"
  ```

## Project structure

```
multi-agent-report-generator/
├── agents.py          # Core: 3 agents + orchestrator + retry/logging logic
├── db.py              # SQLite storage for report history
├── app.py             # Flask app: dashboard, generate endpoint, report views
├── templates/
│   ├── index.html     # Main dashboard (form + live status + history)
│   └── report.html     # Single saved-report view
├── requirements.txt
├── .env.example
└── README.md
```

## Possible extensions (good "what would you add next" answers)

- Swap the pipeline pattern for a real agentic loop (e.g. LangGraph) where the
  Report Writer can send work *back* to the Researcher if it thinks a section
  is thin — true agentic feedback instead of a one-way pipeline.
- Add a 4th "Fact-Checker" agent that cross-checks report claims against the
  original sources before the report is finalized.
- Swap DuckDuckGo search for a paid, more reliable search API (SerpAPI,
  Tavily, Bing Search API) for production use.
- Export reports directly to PDF instead of just Markdown.
