import json
import re

from openai import OpenAI

from stem_agent.genome import AgentGenome
from stem_agent.llm import chat_completion_kwargs, chat_model
from stem_agent.tools.registry import TOOL_REGISTRY, get_tool_catalog_description

PROMPT = """
Design a specialized AI agent for: "{task_class}"

Domain knowledge:
{knowledge_json}

Available tools:
{tool_catalog}

Respond ONLY with valid JSON:
{{
  "system_prompt": "detailed system prompt 200-300 words",
  "tools_enabled": ["tool_name_1", "tool_name_2"],
  "pipeline_steps": ["step 1", "step 2", "step 3"],
  "analysis_focus": ["focus 1", "focus 2"],
  "design_rationale": "why these choices"
}}

Valid tool names: {tool_names}

Important constraints:
- Prioritize benchmark issue detection over generic style feedback.
- Favor tools that detect concrete bugs/security problems.
- Always include at least these tools when available: ast_analyzer, pattern_matcher, security_scanner.
- The agent must produce concise, high-precision findings.
"""


def differentiate(
    task_class: str, knowledge: dict, client: OpenAI, *, seed: int | None = None
) -> AgentGenome:
    tool_names = list(TOOL_REGISTRY.keys())
    response = client.chat.completions.create(
        model=chat_model(),
        messages=[
            {"role": "system", "content": "Respond only with valid JSON. No markdown."},
            {
                "role": "user",
                "content": PROMPT.format(
                    task_class=task_class,
                    knowledge_json=json.dumps(knowledge, indent=2),
                    tool_catalog=get_tool_catalog_description(),
                    tool_names=", ".join(tool_names),
                ),
            },
        ],
        max_tokens=1000,
        **chat_completion_kwargs(seed),
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        config = json.loads(raw)
    except json.JSONDecodeError:
        config = {
            "system_prompt": (
                f"You are a specialized {task_class} agent. Find bugs, security issues, "
                "and correctness problems. For each issue include the problem, line number, and fix."
            ),
            "tools_enabled": ["ast_analyzer", "pattern_matcher", "security_scanner"],
            "pipeline_steps": ["understand intent", "run tools", "check logic", "compile findings"],
            "analysis_focus": ["correctness", "security", "resource management"],
            "design_rationale": "fallback config",
        }

    valid_tools = [t for t in config.get("tools_enabled", []) if t in TOOL_REGISTRY]
    required_tools = ["ast_analyzer", "pattern_matcher", "security_scanner"]
    for required in required_tools:
        if required in TOOL_REGISTRY and required not in valid_tools:
            valid_tools.append(required)
    if not valid_tools:
        valid_tools = required_tools

    return AgentGenome(
        system_prompt=config.get("system_prompt", ""),
        tools_enabled=valid_tools,
        pipeline_steps=config.get("pipeline_steps", []),
        analysis_focus=config.get("analysis_focus", []),
        generation=0,
        rationale=config.get("design_rationale", ""),
    )

