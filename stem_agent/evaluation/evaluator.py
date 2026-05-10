"""
Genome evaluation against the benchmark.

Scoring uses **structured JSON output only**: the model must return a top-level object
with an ``issues`` array of objects that include a ``type`` field. Invalid JSON or wrong
shape yields no predicted issues for that example (high penalty on recall).

This measures taxonomy-aligned reporting; it is not a substitute for human judgment
or proof that the agent "understands" the code.
"""

from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

from stem_agent.evaluation.benchmark import get_split, taxonomy_types
from stem_agent.genome import AgentGenome
from stem_agent.llm import chat_completion_kwargs, chat_model
from stem_agent.tools.registry import run_tools

_TAXONOMY = taxonomy_types()


def _normalize_issue_type(raw: str) -> str:
    return raw.strip().lower()


def _extract_predicted_issue_types_strict(output: str) -> list[str]:
    """
    Parse model output for predicted issue types.

    Accepts:
    - A JSON object: {\"issues\": [{\"type\": \"...\", ...}, ...]}
    - A bare JSON array of issue objects (legacy)

    Returns lowercase types. Types not in the benchmark taxonomy are still counted
    as predictions (hurts precision) so the model is incentivized to use the vocabulary.
    """
    text = output.strip()
    if not text:
        return []

    try:
        parsed: Any = json.loads(text)
    except json.JSONDecodeError:
        # Strip common markdown fences if the payload is still valid JSON inside
        cleaned = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            return []

    if isinstance(parsed, dict):
        issues = parsed.get("issues")
    elif isinstance(parsed, list):
        issues = parsed
    else:
        return []

    if not isinstance(issues, list):
        return []

    issue_types: list[str] = []
    for item in issues:
        if not isinstance(item, dict):
            continue
        issue_type = item.get("type")
        if not isinstance(issue_type, str):
            continue
        normalized = _normalize_issue_type(issue_type)
        if normalized:
            issue_types.append(normalized)
    return issue_types


def run_agent(
    genome: AgentGenome,
    example: dict,
    client: OpenAI,
    *,
    seed: int | None = None,
) -> str:
    tool_results = run_tools(example["code"], genome.tools_enabled)

    tool_context = ""
    if tool_results:
        tool_context = "\n\nStatic analysis output:\n"
        for name, result in tool_results.items():
            tool_context += f"\n{name}:\n{json.dumps(result, indent=2)}\n"

    pipeline_context = ""
    if genome.pipeline_steps:
        pipeline_context = "\n\nFollow this pipeline:\n" + "\n".join(
            f"{i + 1}. {step}" for i, step in enumerate(genome.pipeline_steps)
        )

    focus_context = ""
    if genome.analysis_focus:
        focus_context = "\n\nFocus on: " + ", ".join(genome.analysis_focus)

    taxonomy = ", ".join(_TAXONOMY)
    response = client.chat.completions.create(
        model=chat_model(),
        messages=[
            {"role": "system", "content": genome.system_prompt},
            {
                "role": "user",
                "content": (
                    f"Analyze this Python code:\n\n```python\n{example['code']}\n```"
                    f"{tool_context}{pipeline_context}{focus_context}\n\n"
                    "Return ONLY a single JSON object (no markdown) in exactly this shape:\n"
                    '{"issues": [{"type": "<taxonomy label>", "line": <int or null>, '
                    '"fix": "<short fix>"}]}\n'
                    f"The `type` field MUST be one of these labels (verbatim after lowercasing): "
                    f"{taxonomy}\n"
                    "If there are no issues, return {\"issues\": []}."
                ),
            },
        ],
        max_tokens=600,
        **chat_completion_kwargs(seed),
    )
    return response.choices[0].message.content or ""


def evaluate_genome(
    genome: AgentGenome,
    split: str,
    client: OpenAI,
    verbose: bool = False,
    *,
    seed: int | None = None,
) -> dict:
    examples = get_split(split)
    total_tp = total_gt = total_predicted = 0
    failure_cases = []

    for ex in examples:
        output = run_agent(genome, ex, client, seed=seed)
        predicted_types = _extract_predicted_issue_types_strict(output)
        predicted_set = set(predicted_types)

        detected = []
        for issue in ex["issues"]:
            gt_type = _normalize_issue_type(issue["type"])
            detected.append(gt_type in predicted_set)

        tp = sum(detected)
        gt = len(ex["issues"])
        pred = len(predicted_set)

        total_tp += tp
        total_gt += gt
        total_predicted += pred

        missed = [ex["issues"][i] for i, found in enumerate(detected) if not found]
        if missed:
            failure_cases.append(
                {
                    "id": ex["id"],
                    "description": ex["description"],
                    "missed_issues": missed,
                    "agent_output_snippet": output[:400],
                }
            )

        if verbose:
            status = "PASS" if tp == gt else f"MISS {gt - tp}/{gt}"
            print(f"  [{ex['id']}] {ex['description']}: {status}")

    precision = total_tp / total_predicted if total_predicted else 0.0
    recall = total_tp / total_gt if total_gt else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "total_tp": total_tp,
        "total_gt": total_gt,
        "total_predicted": total_predicted,
        "failure_cases": failure_cases,
        "metric": "structured_json_taxonomy",
    }
