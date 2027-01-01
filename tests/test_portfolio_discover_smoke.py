"""One-shot smoke: every offline discover-import sketch produces RELAI JSON."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main

ROOT = Path(__file__).resolve().parents[1]

# Keep in sync with examples/portable-discover/README.md sketch table.
EXPECTED_DISCOVER_IMPORTERS = 174

CASES: list[tuple[str, list[str]]] = [
    (
        "autofa",
        [
            "autofa-discover-import",
            str(ROOT / "examples/autofa/discover-sketch.json"),
        ],
    ),
    (
        "autofa-kga",
        [
            "autofa-discover-import",
            str(ROOT / "examples/autofa/kga-skillevaluator-tier1-sketch.json"),
        ],
    ),
    (
        "agent-crop",
        [
            "agent-crop-discover-import",
            str(ROOT / "examples/agent-crop/events-sketch.jsonl"),
            "--export-id",
            "portfolio-discover-smoke",
        ],
    ),
    (
        "tinman",
        ["tinman-openclaw-discover-import", str(ROOT / "examples/tinman-openclaw/report-sketch.json")],
    ),
    ("mcpmark", ["mcpmark-discover-import", str(ROOT / "examples/mcpmark/report-sketch.json")]),
    ("evalview", ["evalview-discover-import", str(ROOT / "examples/evalview/diff-sketch.json")]),
    (
        "agent-skills-eval",
        [
            "agent-skills-eval-discover-import",
            str(ROOT / "examples/agent-skills-eval/report-sketch.json"),
        ],
    ),
    (
        "skillgrade",
        ["skillgrade-discover-import", str(ROOT / "examples/skillgrade/summary-sketch.json")],
    ),
    (
        "harbor-run",
        ["harbor-run-discover-import", str(ROOT / "examples/harbor/run-summary-sketch.json")],
    ),
    (
        "harness-eval-verdict",
        [
            "harness-eval-verdict-discover-import",
            str(ROOT / "examples/harness-eval/verdict-sketch.json"),
        ],
    ),
    (
        "inspect-eval",
        [
            "inspect-eval-discover-import",
            str(ROOT / "examples/inspect/run-summary-sketch.json"),
        ],
    ),
    (
        "langextract",
        [
            "langextract-discover-import",
            str(ROOT / "examples/langextract/run-summary-sketch.json"),
        ],
    ),
    (
        "bloom-rollout",
        [
            "bloom-rollout-discover-import",
            str(ROOT / "examples/bloom/run-summary-sketch.json"),
        ],
    ),
    (
        "tau2",
        ["tau2-discover-import", str(ROOT / "examples/tau2/run-summary-sketch.json")],
    ),
    (
        "claw-eval",
        ["claw-eval-discover-import", str(ROOT / "examples/claw-eval/pass3-summary-sketch.json")],
    ),
    (
        "frontier-harness",
        [
            "frontier-harness-discover-import",
            str(ROOT / "examples/frontier-harness/run-summary-sketch.json"),
        ],
    ),
    (
        "sanityharness",
        [
            "sanityharness-discover-import",
            str(ROOT / "examples/sanityharness/summary-sketch.json"),
        ],
    ),
    (
        "rsi-eval",
        [
            "rsi-eval-discover-import",
            str(ROOT / "examples/rsi-eval/run-summary-sketch.json"),
        ],
    ),
    (
        "dab",
        [
            "dab-discover-import",
            str(ROOT / "examples/dab/summary-sketch.json"),
        ],
    ),
    (
        "browsecomp",
        [
            "browsecomp-discover-import",
            str(ROOT / "examples/browsecomp/summary-sketch.json"),
        ],
    ),
    (
        "skillevaluator",
        [
            "skillevaluator-discover-import",
            str(ROOT / "examples/skillevaluator/summary-sketch.json"),
        ],
    ),
    (
        "verdict",
        [
            "verdict-discover-import",
            str(ROOT / "examples/verdict/summary-sketch.json"),
        ],
    ),
    (
        "abstain",
        [
            "abstain-discover-import",
            str(ROOT / "examples" / "abstain" / "summary-sketch.json"),
        ],
    ),
    (
        "a2a",
        [
            "a2a-discover-import",
            str(ROOT / "examples" / "a2a" / "hold-sketch.json"),
        ],
    ),
    (
        "adk",
        [
            "adk-discover-import",
            str(ROOT / "examples" / "adk" / "hold-sketch.json"),
        ],
    ),
    (
        "acg",
        [
            "acg-discover-import",
            str(ROOT / "examples" / "acg" / "summary-sketch.json"),
        ],
    ),
    (
        "resolvelab",
        [
            "resolvelab-discover-import",
            str(ROOT / "examples" / "resolvelab" / "episode-summary-sketch.json"),
        ],
    ),
    (
        "tracely",
        [
            "tracely-discover-import",
            str(ROOT / "examples" / "tracely" / "gate-run-sketch.json"),
        ],
    ),
    (
        "tracerecheck",
        [
            "tracerecheck-discover-import",
            str(ROOT / "examples" / "tracerecheck" / "recheck-sketch.json"),
        ],
    ),
    (
        "agent-eval-contract",
        [
            "aec-discover-import",
            str(ROOT / "examples" / "agent-eval-contract" / "hold-sketch.json"),
        ],
    ),
    (
        "tool-eval-bench",
        [
            "teb-discover-import",
            str(ROOT / "examples" / "tool-eval-bench" / "hold-sketch.json"),
        ],
    ),
    (
        "waza",
        [
            "waza-discover-import",
            str(ROOT / "examples" / "waza" / "hold-sketch.json"),
        ],
    ),
    (
        "kitaru",
        [
            "kitaru-discover-import",
            str(ROOT / "examples" / "kitaru" / "hold-sketch.json"),
        ],
    ),
    (
        "vercel-agent-eval",
        [
            "vercel-agent-eval-discover-import",
            str(ROOT / "examples" / "vercel-agent-eval" / "hold-sketch.json"),
        ],
    ),
    (
        "parsebench",
        [
            "parsebench-discover-import",
            str(ROOT / "examples" / "parsebench" / "hold-sketch.json"),
        ],
    ),
    (
        "strands-eval",
        [
            "strands-eval-discover-import",
            str(ROOT / "examples" / "strands-eval" / "hold-sketch.json"),
        ],
    ),
    (
        "roller-bench",
        [
            "roller-bench-discover-import",
            str(ROOT / "examples" / "roller" / "bench-hold-sketch.json"),
        ],
    ),
    (
        "assert-eval",
        [
            "assert-eval-discover-import",
            str(ROOT / "examples" / "assert-eval" / "hold-sketch.json"),
        ],
    ),
    (
        "waku-gate",
        [
            "waku-gate-discover-import",
            str(ROOT / "examples" / "waku-gate" / "hold-sketch.json"),
        ],
    ),
    (
        "hindsight-session",
        [
            "hindsight-session-discover-import",
            str(ROOT / "examples" / "hindsight-session" / "hold-sketch.json"),
        ],
    ),
    (
        "safelabs-eval",
        [
            "safelabs-eval-discover-import",
            str(ROOT / "examples" / "safelabs-eval" / "hold-sketch.json"),
        ],
    ),
    (
        "clawprobench",
        [
            "clawprobench-discover-import",
            str(ROOT / "examples" / "clawprobench" / "hold-sketch.json"),
        ],
    ),
    (
        "agentdojo",
        [
            "agentdojo-discover-import",
            str(ROOT / "examples" / "agentdojo" / "hold-sketch.json"),
        ],
    ),
    (
        "agentops",
        [
            "agentops-discover-import",
            str(ROOT / "examples" / "agentops" / "hold-sketch.json"),
        ],
    ),
    (
        "runpod",
        [
            "runpod-discover-import",
            str(ROOT / "examples" / "runpod" / "hold-sketch.json"),
        ],
    ),
    (
        "northflank",
        [
            "northflank-discover-import",
            str(ROOT / "examples" / "northflank" / "hold-sketch.json"),
        ],
    ),
    (
        "blaxel",
        [
            "blaxel-discover-import",
            str(ROOT / "examples" / "blaxel" / "hold-sketch.json"),
        ],
    ),
    (
        "baserun",
        [
            "baserun-discover-import",
            str(ROOT / "examples" / "baserun" / "hold-sketch.json"),
        ],
    ),
    (
        "pinchbench",
        [
            "pinchbench-discover-import",
            str(ROOT / "examples" / "pinchbench" / "hold-sketch.json"),
        ],
    ),
    (
        "seclaw",
        [
            "seclaw-discover-import",
            str(ROOT / "examples" / "seclaw" / "hold-sketch.json"),
        ],
    ),
    (
        "adr-detector",
        [
            "adr-detector-discover-import",
            str(ROOT / "examples" / "adr-detector" / "hold-sketch.json"),
        ],
    ),
    (
        "kevlar",
        [
            "kevlar-discover-import",
            str(ROOT / "examples" / "kevlar" / "hold-sketch.json"),
        ],
    ),
    (
        "agent-eval-loop",
        [
            "agent-eval-loop-discover-import",
            str(ROOT / "examples" / "agent-eval-loop" / "hold-sketch.json"),
        ],
    ),
    (
        "adr-bench-run",
        [
            "adr-bench-run-discover-import",
            str(ROOT / "examples" / "adr-bench-run" / "hold-sketch.json"),
        ],
    ),
    (
        "aicgseceval",
        [
            "aicgseceval-discover-import",
            str(ROOT / "examples" / "aicgseceval" / "hold-sketch.json"),
        ],
    ),
    (
        "cyberplayground",
        [
            "cyberplayground-discover-import",
            str(ROOT / "examples" / "cyberplayground" / "hold-sketch.json"),
        ],
    ),
    (
        "cyberplayground-web",
        [
            "cyberplayground-web-discover-import",
            str(ROOT / "examples" / "cyberplayground-web" / "hold-sketch.json"),
        ],
    ),
    (
        "skillsbench",
        [
            "skillsbench-discover-import",
            str(ROOT / "examples" / "skillsbench" / "hold-sketch.json"),
        ],
    ),
    (
        "futureagi",
        [
            "futureagi-discover-import",
            str(ROOT / "examples" / "futureagi" / "hold-sketch.json"),
        ],
    ),
    (
        "nemogym",
        [
            "nemogym-discover-import",
            str(ROOT / "examples" / "nemogym" / "hold-sketch.json"),
        ],
    ),
    (
        "agentenv",
        [
            "agentenv-discover-import",
            str(ROOT / "examples" / "agentenv" / "hold-sketch.json"),
        ],
    ),
    (
        "clawbench",
        [
            "clawbench-discover-import",
            str(ROOT / "examples" / "clawbench" / "hold-sketch.json"),
        ],
    ),
    (
        "pandaprobe",
        [
            "pandaprobe-discover-import",
            str(ROOT / "examples" / "pandaprobe" / "hold-sketch.json"),
        ],
    ),
    (
        "traceroot",
        [
            "traceroot-discover-import",
            str(ROOT / "examples" / "traceroot" / "hold-sketch.json"),
        ],
    ),
    (
        "agentstrace",
        [
            "agentstrace-discover-import",
            str(ROOT / "examples" / "agentstrace" / "hold-sketch.json"),
        ],
    ),
    (
        "agentrail",
        [
            "agentrail-discover-import",
            str(ROOT / "examples" / "agentrail" / "hold-sketch.json"),
        ],
    ),
    (
        "noca",
        [
            "noca-discover-import",
            str(ROOT / "examples" / "noca" / "hold-sketch.json"),
        ],
    ),
    (
        "sandbox-conformance",
        [
            "sandbox-conformance-discover-import",
            str(ROOT / "examples" / "sandbox-conformance" / "hold-sketch.json"),
        ],
    ),
    (
        "harness2",
        [
            "harness2-discover-import",
            str(ROOT / "examples" / "harness2" / "hold-sketch.json"),
        ],
    ),
    (
        "shannon",
        [
            "shannon-discover-import",
            str(ROOT / "examples" / "shannon" / "hold-sketch.json"),
        ],
    ),
    (
        "websitebench",
        [
            "websitebench-discover-import",
            str(ROOT / "examples" / "websitebench" / "hold-sketch.json"),
        ],
    ),
    (
        "ifixai",
        [
            "ifixai-discover-import",
            str(ROOT / "examples" / "ifixai" / "hold-sketch.json"),
        ],
    ),
    (
        "mlebench",
        [
            "mlebench-discover-import",
            str(ROOT / "examples" / "mlebench" / "hold-sketch.json"),
        ],
    ),
    (
        "mineru",
        [
            "mineru-discover-import",
            str(ROOT / "examples" / "mineru" / "hold-sketch.json"),
        ],
    ),
    (
        "marker",
        [
            "marker-discover-import",
            str(ROOT / "examples" / "marker" / "hold-sketch.json"),
        ],
    ),
    (
        "mastra",
        [
            "mastra-discover-import",
            str(ROOT / "examples" / "mastra" / "hold-sketch.json"),
        ],
    ),
    (
        "surya",
        [
            "surya-discover-import",
            str(ROOT / "examples" / "surya" / "hold-sketch.json"),
        ],
    ),
    (
        "olmocr",
        [
            "olmocr-discover-import",
            str(ROOT / "examples" / "olmocr" / "hold-sketch.json"),
        ],
    ),
    (
        "paddleocr",
        [
            "paddleocr-discover-import",
            str(ROOT / "examples" / "paddleocr" / "hold-sketch.json"),
        ],
    ),
    (
        "nougat",
        [
            "nougat-discover-import",
            str(ROOT / "examples" / "nougat" / "hold-sketch.json"),
        ],
    ),
    (
        "deepseek-ocr",
        [
            "deepseek-ocr-discover-import",
            str(ROOT / "examples" / "deepseek-ocr" / "hold-sketch.json"),
        ],
    ),
    (
        "fastmcp",
        [
            "fastmcp-discover-import",
            str(ROOT / "examples" / "fastmcp" / "hold-sketch.json"),
        ],
    ),
    (
        "openhands",
        [
            "openhands-discover-import",
            str(ROOT / "examples" / "openhands" / "hold-sketch.json"),
        ],
    ),
    (
        "rag-anything",
        [
            "rag-anything-discover-import",
            str(ROOT / "examples" / "rag-anything" / "hold-sketch.json"),
        ],
    ),
    (
        "verifiers",
        [
            "verifiers-discover-import",
            str(ROOT / "examples" / "verifiers" / "hold-sketch.json"),
        ],
    ),
    (
        "giskard",
        [
            "giskard-discover-import",
            str(ROOT / "examples" / "giskard" / "hold-sketch.json"),
        ],
    ),
    (
        "langfuse",
        [
            "langfuse-discover-import",
            str(ROOT / "examples" / "langfuse" / "hold-sketch.json"),
        ],
    ),
    (
        "opik",
        [
            "opik-discover-import",
            str(ROOT / "examples" / "opik" / "hold-sketch.json"),
        ],
    ),
    (
        "langwatch",
        [
            "langwatch-discover-import",
            str(ROOT / "examples" / "langwatch" / "hold-sketch.json"),
        ],
    ),
    (
        "phoenix",
        [
            "phoenix-discover-import",
            str(ROOT / "examples" / "phoenix" / "hold-sketch.json"),
        ],
    ),
    (
        "deepeval",
        [
            "deepeval-discover-import",
            str(ROOT / "examples" / "deepeval" / "hold-sketch.json"),
        ],
    ),
    (
        "trulens",
        [
            "trulens-discover-import",
            str(ROOT / "examples" / "trulens" / "hold-sketch.json"),
        ],
    ),
    (
        "openlit",
        [
            "openlit-discover-import",
            str(ROOT / "examples" / "openlit" / "hold-sketch.json"),
        ],
    ),
    (
        "mlflow",
        [
            "mlflow-discover-import",
            str(ROOT / "examples" / "mlflow" / "hold-sketch.json"),
        ],
    ),
    (
        "laminar",
        [
            "laminar-discover-import",
            str(ROOT / "examples" / "laminar" / "hold-sketch.json"),
        ],
    ),
    (
        "helicone",
        [
            "helicone-discover-import",
            str(ROOT / "examples" / "helicone" / "hold-sketch.json"),
        ],
    ),
    (
        "autoevals",
        [
            "autoevals-discover-import",
            str(ROOT / "examples" / "autoevals" / "hold-sketch.json"),
        ],
    ),
    (
        "langsmith",
        [
            "langsmith-discover-import",
            str(ROOT / "examples" / "langsmith" / "hold-sketch.json"),
        ],
    ),
    (
        "ragas",
        [
            "ragas-discover-import",
            str(ROOT / "examples" / "ragas" / "hold-sketch.json"),
        ],
    ),
    (
        "promptfoo",
        [
            "promptfoo-discover-import",
            str(ROOT / "examples" / "promptfoo" / "hold-sketch.json"),
        ],
    ),
    (
        "jina-reader",
        [
            "jina-reader-discover-import",
            str(ROOT / "examples" / "jina-reader" / "hold-sketch.json"),
        ],
    ),
    (
        "scrapegraph",
        [
            "scrapegraph-discover-import",
            str(ROOT / "examples" / "scrapegraph" / "hold-sketch.json"),
        ],
    ),
    (
        "crawl4ai",
        [
            "crawl4ai-discover-import",
            str(ROOT / "examples" / "crawl4ai" / "hold-sketch.json"),
        ],
    ),
    (
        "stagehand",
        [
            "stagehand-discover-import",
            str(ROOT / "examples" / "stagehand" / "hold-sketch.json"),
        ],
    ),
    (
        "judgeval",
        [
            "judgeval-discover-import",
            str(ROOT / "examples" / "judgeval" / "hold-sketch.json"),
        ],
    ),
    (
        "openllmetry",
        [
            "openllmetry-discover-import",
            str(ROOT / "examples" / "openllmetry" / "hold-sketch.json"),
        ],
    ),
    (
        "weave",
        [
            "weave-discover-import",
            str(ROOT / "examples" / "weave" / "hold-sketch.json"),
        ],
    ),
    (
        "litellm",
        [
            "litellm-discover-import",
            str(ROOT / "examples" / "litellm" / "hold-sketch.json"),
        ],
    ),
    (
        "garak",
        [
            "garak-discover-import",
            str(ROOT / "examples" / "garak" / "hold-sketch.json"),
        ],
    ),
    (
        "portkey",
        [
            "portkey-discover-import",
            str(ROOT / "examples" / "portkey" / "hold-sketch.json"),
        ],
    ),
    (
        "agenta",
        [
            "agenta-discover-import",
            str(ROOT / "examples" / "agenta" / "hold-sketch.json"),
        ],
    ),
    (
        "evidently",
        [
            "evidently-discover-import",
            str(ROOT / "examples" / "evidently" / "hold-sketch.json"),
        ],
    ),
    (
        "openai-evals",
        [
            "openai-evals-discover-import",
            str(ROOT / "examples" / "openai-evals" / "hold-sketch.json"),
        ],
    ),
    (
        "lm-eval-harness",
        [
            "lm-eval-harness-discover-import",
            str(ROOT / "examples" / "lm-eval-harness" / "hold-sketch.json"),
        ],
    ),
    (
        "evalscope",
        [
            "evalscope-discover-import",
            str(ROOT / "examples" / "evalscope" / "hold-sketch.json"),
        ],
    ),
    (
        "routellm",
        [
            "routellm-discover-import",
            str(ROOT / "examples" / "routellm" / "hold-sketch.json"),
        ],
    ),
    (
        "ragaai-catalyst",
        [
            "ragaai-catalyst-discover-import",
            str(ROOT / "examples" / "ragaai-catalyst" / "hold-sketch.json"),
        ],
    ),
    (
        "agno",
        [
            "agno-discover-import",
            str(ROOT / "examples" / "agno" / "hold-sketch.json"),
        ],
    ),
    (
        "pydantic-ai",
        [
            "pydantic-ai-discover-import",
            str(ROOT / "examples" / "pydantic-ai" / "hold-sketch.json"),
        ],
    ),
    (
        "smolagents",
        [
            "smolagents-discover-import",
            str(ROOT / "examples" / "smolagents" / "hold-sketch.json"),
        ],
    ),
    (
        "browserbase",
        [
            "browserbase-discover-import",
            str(ROOT / "examples" / "browserbase" / "hold-sketch.json"),
        ],
    ),
    (
        "browser-use",
        [
            "browser-use-discover-import",
            str(ROOT / "examples" / "browser-use" / "hold-sketch.json"),
        ],
    ),
    (
        "camel",
        [
            "camel-discover-import",
            str(ROOT / "examples" / "camel" / "hold-sketch.json"),
        ],
    ),
    (
        "crewai",
        [
            "crewai-discover-import",
            str(ROOT / "examples" / "crewai" / "hold-sketch.json"),
        ],
    ),
    (
        "langchain",
        [
            "langchain-discover-import",
            str(ROOT / "examples" / "langchain" / "hold-sketch.json"),
        ],
    ),
    (
        "langgraph",
        [
            "langgraph-discover-import",
            str(ROOT / "examples" / "langgraph" / "hold-sketch.json"),
        ],
    ),
    (
        "autogen",
        [
            "autogen-discover-import",
            str(ROOT / "examples" / "autogen" / "hold-sketch.json"),
        ],
    ),
    (
        "llama-index",
        [
            "llama-index-discover-import",
            str(ROOT / "examples" / "llama-index" / "hold-sketch.json"),
        ],
    ),
    (
        "llamaparse",
        [
            "llamaparse-discover-import",
            str(ROOT / "examples" / "llamaparse" / "hold-sketch.json"),
        ],
    ),
    (
        "llm-graph-builder",
        [
            "llm-graph-builder-discover-import",
            str(ROOT / "examples" / "llm-graph-builder" / "hold-sketch.json"),
        ],
    ),
    (
        "pathway",
        [
            "pathway-discover-import",
            str(ROOT / "examples" / "pathway" / "hold-sketch.json"),
        ],
    ),
    (
        "docling",
        [
            "docling-discover-import",
            str(ROOT / "examples" / "docling" / "hold-sketch.json"),
        ],
    ),
    (
        "dspy",
        [
            "dspy-discover-import",
            str(ROOT / "examples" / "dspy" / "hold-sketch.json"),
        ],
    ),
    (
        "instructor",
        [
            "instructor-discover-import",
            str(ROOT / "examples" / "instructor" / "hold-sketch.json"),
        ],
    ),
    (
        "semantic-kernel",
        [
            "semantic-kernel-discover-import",
            str(ROOT / "examples" / "semantic-kernel" / "hold-sketch.json"),
        ],
    ),
    (
        "mirascope",
        [
            "mirascope-discover-import",
            str(ROOT / "examples" / "mirascope" / "hold-sketch.json"),
        ],
    ),
    (
        "outlines",
        [
            "outlines-discover-import",
            str(ROOT / "examples" / "outlines" / "hold-sketch.json"),
        ],
    ),
    (
        "guardrails",
        [
            "guardrails-discover-import",
            str(ROOT / "examples" / "guardrails" / "hold-sketch.json"),
        ],
    ),
    (
        "baml",
        [
            "baml-discover-import",
            str(ROOT / "examples" / "baml" / "hold-sketch.json"),
        ],
    ),
    (
        "beeai",
        [
            "beeai-discover-import",
            str(ROOT / "examples" / "beeai" / "hold-sketch.json"),
        ],
    ),
    (
        "agentscope",
        [
            "agentscope-discover-import",
            str(ROOT / "examples" / "agentscope" / "hold-sketch.json"),
        ],
    ),
    (
        "atomic-agents",
        [
            "atomic-agents-discover-import",
            str(ROOT / "examples" / "atomic-agents" / "hold-sketch.json"),
        ],
    ),
    (
        "swarms",
        [
            "swarms-discover-import",
            str(ROOT / "examples" / "swarms" / "hold-sketch.json"),
        ],
    ),
    (
        "skyvern",
        [
            "skyvern-discover-import",
            str(ROOT / "examples" / "skyvern" / "hold-sketch.json"),
        ],
    ),
    (
        "controlflow",
        [
            "controlflow-discover-import",
            str(ROOT / "examples" / "controlflow" / "hold-sketch.json"),
        ],
    ),
    (
        "agent-framework",
        [
            "agent-framework-discover-import",
            str(ROOT / "examples" / "agent-framework" / "hold-sketch.json"),
        ],
    ),
    (
        "composio",
        [
            "composio-discover-import",
            str(ROOT / "examples" / "composio" / "hold-sketch.json"),
        ],
    ),
    (
        "e2b",
        [
            "e2b-discover-import",
            str(ROOT / "examples" / "e2b" / "hold-sketch.json"),
        ],
    ),
    (
        "daytona",
        [
            "daytona-discover-import",
            str(ROOT / "examples" / "daytona" / "hold-sketch.json"),
        ],
    ),
    (
        "modal",
        [
            "modal-discover-import",
            str(ROOT / "examples" / "modal" / "hold-sketch.json"),
        ],
    ),
    (
        "marvin",
        [
            "marvin-discover-import",
            str(ROOT / "examples" / "marvin" / "hold-sketch.json"),
        ],
    ),
    (
        "sglang",
        [
            "sglang-discover-import",
            str(ROOT / "examples" / "sglang" / "hold-sketch.json"),
        ],
    ),
    (
        "vllm",
        [
            "vllm-discover-import",
            str(ROOT / "examples" / "vllm" / "hold-sketch.json"),
        ],
    ),
    (
        "llama-cpp",
        [
            "llama-cpp-discover-import",
            str(ROOT / "examples" / "llama-cpp" / "hold-sketch.json"),
        ],
    ),
    (
        "ollama",
        [
            "ollama-discover-import",
            str(ROOT / "examples" / "ollama" / "hold-sketch.json"),
        ],
    ),
    (
        "lmdeploy",
        [
            "lmdeploy-discover-import",
            str(ROOT / "examples" / "lmdeploy" / "hold-sketch.json"),
        ],
    ),
    (
        "haystack",
        [
            "haystack-discover-import",
            str(ROOT / "examples" / "haystack" / "hold-sketch.json"),
        ],
    ),
    (
        "tensorrt-llm",
        [
            "tensorrt-llm-discover-import",
            str(ROOT / "examples" / "tensorrt-llm" / "hold-sketch.json"),
        ],
    ),
    (
        "deepspeed",
        [
            "deepspeed-discover-import",
            str(ROOT / "examples" / "deepspeed" / "hold-sketch.json"),
        ],
    ),
    (
        "unstructured",
        [
            "unstructured-discover-import",
            str(ROOT / "examples" / "unstructured" / "hold-sketch.json"),
        ],
    ),
    (
        "chroma",
        [
            "chroma-discover-import",
            str(ROOT / "examples" / "chroma" / "hold-sketch.json"),
        ],
    ),
    (
        "qdrant",
        [
            "qdrant-discover-import",
            str(ROOT / "examples" / "qdrant" / "hold-sketch.json"),
        ],
    ),
    (
        "lancedb",
        [
            "lancedb-discover-import",
            str(ROOT / "examples" / "lancedb" / "hold-sketch.json"),
        ],
    ),
    (
        "weaviate",
        [
            "weaviate-discover-import",
            str(ROOT / "examples" / "weaviate" / "hold-sketch.json"),
        ],
    ),
    (
        "milvus",
        [
            "milvus-discover-import",
            str(ROOT / "examples" / "milvus" / "hold-sketch.json"),
        ],
    ),
    (
        "mem0",
        [
            "mem0-discover-import",
            str(ROOT / "examples" / "mem0" / "hold-sketch.json"),
        ],
    ),
    (
        "zep",
        [
            "zep-discover-import",
            str(ROOT / "examples" / "zep" / "hold-sketch.json"),
        ],
    ),
    (
        "graphiti",
        [
            "graphiti-discover-import",
            str(ROOT / "examples" / "graphiti" / "hold-sketch.json"),
        ],
    ),
    (
        "graphrag",
        [
            "graphrag-discover-import",
            str(ROOT / "examples" / "graphrag" / "hold-sketch.json"),
        ],
    ),
    (
        "lightrag",
        [
            "lightrag-discover-import",
            str(ROOT / "examples" / "lightrag" / "hold-sketch.json"),
        ],
    ),
    (
        "letta",
        [
            "letta-discover-import",
            str(ROOT / "examples" / "letta" / "hold-sketch.json"),
        ],
    ),
    (
        "cognee",
        [
            "cognee-discover-import",
            str(ROOT / "examples" / "cognee" / "hold-sketch.json"),
        ],
    ),
    (
        "firecrawl",
        [
            "firecrawl-discover-import",
            str(ROOT / "examples" / "firecrawl" / "hold-sketch.json"),
        ],
    ),
    (
        "guidance",
        [
            "guidance-discover-import",
            str(ROOT / "examples" / "guidance" / "hold-sketch.json"),
        ],
    ),
]


class PortfolioDiscoverSmokeTests(unittest.TestCase):
    def test_discover_importer_count_matches_index(self) -> None:
        self.assertEqual(len(CASES), EXPECTED_DISCOVER_IMPORTERS)

    def test_all_discover_import_sketches(self) -> None:
        for name, base_argv in CASES:
            with self.subTest(importer=name):
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / f"{name}-discover.json"
                    argv = [*base_argv, "--json-out", str(out)]
                    self.assertEqual(main(argv), 0, msg=f"{name} CLI failed")
                    payload = json.loads(out.read_text(encoding="utf-8"))
                    self.assertEqual(payload["schema_version"], 1)
                    self.assertIn("findings", payload)
                    self.assertIn(payload["gate_status"], ("pass", "fail", "unknown"))


if __name__ == "__main__":
    unittest.main()
