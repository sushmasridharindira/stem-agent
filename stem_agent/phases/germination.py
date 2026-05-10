import json
import re

from openai import OpenAI

from stem_agent.llm import chat_completion_kwargs, chat_model

PROMPT = """
You are a research agent. Analyze the task class: "{task_class}"

Produce a JSON knowledge base with these exact keys:
{{
  "key_subproblems": ["..."],
  "expert_workflow": ["step 1", "step 2"],
  "common_tools": ["..."],
  "failure_modes": ["..."],
  "success_criteria": ["..."],
  "agent_requirements": ["..."]
}}

Respond ONLY with valid JSON. No markdown, no extra text.
"""


def germinate(task_class: str, client: OpenAI, *, seed: int | None = None) -> dict:
    response = client.chat.completions.create(
        model=chat_model(),
        messages=[
            {
                "role": "system",
                "content": "Respond only with valid JSON. No markdown fences.",
            },
            {"role": "user", "content": PROMPT.format(task_class=task_class)},
        ],
        max_tokens=1000,
        **chat_completion_kwargs(seed),
    )
    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "key_subproblems": ["find bugs", "assess severity", "suggest fixes"],
            "expert_workflow": ["read code", "check patterns", "verify logic"],
            "common_tools": ["static analysis", "pattern matching"],
            "failure_modes": ["missing subtle bugs", "too many false positives"],
            "success_criteria": ["high recall", "actionable feedback"],
            "agent_requirements": ["systematic approach", "pattern recognition"],
        }

