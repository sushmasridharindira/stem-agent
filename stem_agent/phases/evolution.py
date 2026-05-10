import copy
import json
import re

from openai import OpenAI

from stem_agent.genome import AgentGenome
from stem_agent.llm import chat_completion_kwargs, chat_model
from stem_agent.tools.registry import TOOL_REGISTRY

PROMPT = """
You are improving an AI code-review agent via **small, reversible edits**.
Do not rewrite the entire system prompt from scratch unless absolutely necessary.

Task class: "{task_class}"
Generation: {generation}
Current score: F1={score:.3f}  Precision={precision:.3f}  Recall={recall:.3f}

Current config:
{genome_repr}

Cases it FAILED (missed these bugs):
{failures}

Propose a **minimal** mutation:
- Prefer `tools_add` / `tools_remove` toggles and a short `system_prompt_append` over replacing the whole prompt.
- `pipeline_steps_replace`: only if you must reorder the workflow; otherwise omit it or use [].
- `analysis_focus_add` / `analysis_focus_remove`: small focus tweaks.

Respond ONLY with valid JSON:
{{
  "tools_add": ["tool_name"],
  "tools_remove": [],
  "system_prompt_append": "1-6 sentences of new guidance (or empty string)",
  "analysis_focus_add": [],
  "analysis_focus_remove": [],
  "pipeline_steps_replace": [],
  "changes_rationale": "what changed and why"
}}

Rules:
- Every tool name must be from: {tool_names}
- Arrays may be empty. Use empty string for `system_prompt_append` if no prompt change is needed.
- `pipeline_steps_replace`: either omit the key, or provide a full non-empty list of steps, or [] to leave unchanged.
  If you include the key with [] or omit it, the pipeline is left as-is (same as []).

Optimization goal:
- Maximize F1 on benchmark issue detection, with emphasis on precision.
- Prefer concrete bug/security detections; use the benchmark taxonomy in the agent's instructions.
"""


def evolve(
    task_class: str,
    genome: AgentGenome,
    eval_results: dict,
    client: OpenAI,
    *,
    seed: int | None = None,
) -> AgentGenome:
    failures = eval_results.get("failure_cases", [])
    valid_tools = set(TOOL_REGISTRY.keys())

    new = copy.deepcopy(genome)
    if not failures:
        new.generation = genome.generation + 1
        new.rationale = "No failures - genome stable"
        return new

    failure_text = ""
    for i, case in enumerate(failures[:5], 1):
        failure_text += f"\nCase {i}: {case['description']}\n"
        for issue in case["missed_issues"]:
            failure_text += f"  - [{issue['type']}] {issue['description']}\n"
        failure_text += f"  Agent said: {case['agent_output_snippet'][:200]}\n"

    response = client.chat.completions.create(
        model=chat_model(),
        messages=[
            {"role": "system", "content": "Respond only with valid JSON. No markdown."},
            {
                "role": "user",
                "content": PROMPT.format(
                    task_class=task_class,
                    generation=genome.generation,
                    score=eval_results["f1"],
                    precision=eval_results["precision"],
                    recall=eval_results["recall"],
                    genome_repr=genome.to_prompt_repr(),
                    failures=failure_text,
                    tool_names=", ".join(TOOL_REGISTRY.keys()),
                ),
            },
        ],
        max_tokens=900,
        **chat_completion_kwargs(seed),
    )

    raw = (response.choices[0].message.content or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        mutation = json.loads(raw)
    except json.JSONDecodeError:
        new.generation = genome.generation + 1
        new.rationale = "Parse failed - genome unchanged"
        return new

    for key in ("tools_add", "tools_remove"):
        if key in mutation and mutation[key] is not None:
            mutation[key] = [t for t in mutation[key] if t in valid_tools]

    if mutation.get("tools_add") is None:
        mutation["tools_add"] = []
    if mutation.get("tools_remove") is None:
        mutation["tools_remove"] = []

    # pipeline_steps_replace: missing key or None means leave unchanged; [] means unchanged
    if "pipeline_steps_replace" not in mutation or mutation["pipeline_steps_replace"] is None:
        mutation.pop("pipeline_steps_replace", None)
    elif mutation["pipeline_steps_replace"] == []:
        mutation.pop("pipeline_steps_replace", None)

    changed = new.apply_incremental_mutation(mutation, valid_tools=valid_tools)
    new.generation = genome.generation + 1
    if not new.tools_enabled:
        new.tools_enabled = list(genome.tools_enabled)
    if not changed:
        new.rationale = (new.rationale or "") + " (no-op mutation)"
    return new
