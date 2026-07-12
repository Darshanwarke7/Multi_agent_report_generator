"""
Multi-Agent Research & Report Generator
-----------------------------------------
Three specialized agents that hand off work to each other in a pipeline:

    Researcher  ->  Summarizer  ->  Report Writer

Each agent has its own system prompt / responsibility, its own retry logic,
and logs token usage so the whole run is observable and its cost is trackable.

Uses Groq's free API (fast LPU inference, generous free tier) as the LLM
backend instead of a paid API. Get a free key at https://console.groq.com/keys
"""

import os
import time
import json
from datetime import datetime

from groq import Groq
from ddgs import DDGS

MODEL = "llama-3.3-70b-versatile"  # free on Groq; swap for llama-3.1-8b-instant for faster/cheaper-on-limits
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 2


class AgentError(Exception):
    """Raised when an agent fails after all retries."""
    pass


class RunLogger:
    """Collects step-by-step logs + token/cost usage for one full pipeline run."""

    def __init__(self):
        self.steps = []          # human-readable trace, e.g. for a live UI
        self.usage = []          # [{agent, input_tokens, output_tokens}, ...]

    def log(self, message):
        entry = {"time": datetime.now().strftime("%H:%M:%S"), "message": message}
        self.steps.append(entry)
        print(f"[{entry['time']}] {message}")

    def record_usage(self, agent_name, response):
        u = response.usage  # Groq uses OpenAI-style field names
        self.usage.append({
            "agent": agent_name,
            "input_tokens": u.prompt_tokens,
            "output_tokens": u.completion_tokens,
        })

    def total_tokens(self):
        total_in = sum(u["input_tokens"] for u in self.usage)
        total_out = sum(u["output_tokens"] for u in self.usage)
        return total_in, total_out

    def estimated_cost_usd(self):
        # Groq's free tier has no cost — this stays at $0 unless you're on a paid Groq plan.
        return 0.0


def _call_llm(client, logger, agent_name, system_prompt, user_prompt, max_tokens=1500):
    """Shared helper: calls Groq's chat completion API with retry logic and logs usage."""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            logger.record_usage(agent_name, response)
            text = response.choices[0].message.content
            return text.strip()
        except Exception as e:
            last_error = e
            logger.log(f"⚠️ {agent_name} attempt {attempt} failed: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY_SECONDS)
    raise AgentError(f"{agent_name} failed after {MAX_RETRIES} attempts: {last_error}")


# ---------------------------------------------------------------------------
# Agent 1: Researcher
# ---------------------------------------------------------------------------

def researcher_agent(topic, client, logger, num_queries=4, results_per_query=4):
    """
    Runs several web searches around the topic and returns raw findings
    (title, snippet, url) plus a list of source URLs for citation.
    """
    logger.log(f"🔎 Researcher: generating search queries for '{topic}'")

    query_prompt = (
        f"Generate {num_queries} short, distinct web search queries (3-6 words each) "
        f"to thoroughly research this topic: '{topic}'. "
        f"Return ONLY a JSON array of strings, nothing else."
    )
    raw = _call_llm(
        client, logger, "Researcher (query planning)",
        system_prompt="You are a research planning assistant. Output only valid JSON.",
        user_prompt=query_prompt,
        max_tokens=300,
    )
    try:
        queries = json.loads(raw.strip("` \n").replace("json\n", ""))
        if not isinstance(queries, list):
            raise ValueError
    except Exception:
        logger.log("⚠️ Could not parse queries as JSON, falling back to the raw topic only")
        queries = [topic]

    findings = []
    sources = []
    for q in queries:
        logger.log(f"   → searching: {q}")
        try:
            results = DDGS().text(q, max_results=results_per_query)
            for r in results:
                findings.append({
                    "query": q,
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                })
                if r.get("href"):
                    sources.append(r["href"])
        except Exception as e:
            logger.log(f"   ⚠️ search failed for '{q}': {e}")

    if not findings:
        raise AgentError("Researcher found zero results across all queries — check network/search access.")

    logger.log(f"✅ Researcher: collected {len(findings)} findings from {len(queries)} queries")
    return findings, list(dict.fromkeys(sources))  # de-duped, order-preserved


# ---------------------------------------------------------------------------
# Agent 2: Summarizer
# ---------------------------------------------------------------------------

def summarizer_agent(topic, findings, client, logger):
    """
    Takes raw research findings and condenses them into deduplicated,
    structured key insights.
    """
    logger.log("🧩 Summarizer: condensing raw findings into key insights")

    findings_text = "\n".join(
        f"- [{f['title']}] {f['snippet']} (source: {f['url']})" for f in findings
    )

    system_prompt = (
        "You are a research summarizer. You take messy, overlapping web search "
        "findings and condense them into a clean set of distinct insights. "
        "Remove duplicates, merge overlapping points, discard irrelevant results, "
        "and flag anything that looks contradictory."
    )
    user_prompt = (
        f"Topic: {topic}\n\n"
        f"Raw findings:\n{findings_text}\n\n"
        "Produce 5-8 distinct, clearly-worded key insights as a numbered list. "
        "Each insight should be 1-2 sentences. Do not invent facts not present above."
    )

    summary = _call_llm(
        client, logger, "Summarizer", system_prompt, user_prompt, max_tokens=1000
    )
    logger.log("✅ Summarizer: produced condensed insight list")
    return summary


# ---------------------------------------------------------------------------
# Agent 3: Report Writer
# ---------------------------------------------------------------------------

def report_writer_agent(topic, summary, sources, client, logger):
    """
    Takes the condensed insights and produces a polished Markdown report.
    """
    logger.log("📝 Report Writer: formatting final report")

    sources_text = "\n".join(f"- {s}" for s in sources[:15])

    system_prompt = (
        "You are a professional report writer. Turn condensed research insights "
        "into a clean, well-structured Markdown report suitable for a business "
        "or academic audience."
    )
    user_prompt = (
        f"Topic: {topic}\n\n"
        f"Condensed insights:\n{summary}\n\n"
        f"Available sources:\n{sources_text}\n\n"
        "Write a Markdown report with these sections: "
        "# Title, ## Executive Summary (2-3 sentences), ## Key Findings "
        "(use the insights, expand slightly for readability), "
        "## Conclusion, and ## Sources (list the source URLs given above). "
        "Keep it concise and professional."
    )

    report_md = _call_llm(
        client, logger, "Report Writer", system_prompt, user_prompt, max_tokens=1800
    )
    logger.log("✅ Report Writer: final report ready")
    return report_md


# ---------------------------------------------------------------------------
# Orchestrator — runs the full pipeline
# ---------------------------------------------------------------------------

def run_pipeline(topic, api_key=None):
    """
    Runs the full Researcher -> Summarizer -> Report Writer pipeline for a topic.
    Returns a dict with the report, logs, and usage/cost stats.
    """
    api_key = api_key or os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise AgentError(
            "No GROQ_API_KEY found. Set it in a .env file or environment variable. "
            "Get a free key at https://console.groq.com/keys"
        )

    client = Groq(api_key=api_key)
    logger = RunLogger()
    logger.log(f"🚀 Starting pipeline for topic: '{topic}'")

    findings, sources = researcher_agent(topic, client, logger)
    summary = summarizer_agent(topic, findings, client, logger)
    report_md = report_writer_agent(topic, summary, sources, client, logger)

    total_in, total_out = logger.total_tokens()
    logger.log(
        f"🏁 Pipeline complete. Tokens used: {total_in} in / {total_out} out. "
        f"Estimated cost: ${logger.estimated_cost_usd()}"
    )

    return {
        "topic": topic,
        "report_markdown": report_md,
        "sources": sources,
        "logs": logger.steps,
        "usage": logger.usage,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "estimated_cost_usd": logger.estimated_cost_usd(),
    }


if __name__ == "__main__":
    # Quick terminal test: python agents.py "your topic here"
    import sys
    topic_arg = " ".join(sys.argv[1:]) or "The future of AI agents in enterprise software"
    result = run_pipeline(topic_arg)
    print("\n\n=== FINAL REPORT ===\n")
    print(result["report_markdown"])
