import json
from dataclasses import dataclass, field
from typing import List


@dataclass
class AgentGenome:
    system_prompt: str = ""
    pipeline_steps: List[str] = field(default_factory=list)
    tools_enabled: List[str] = field(default_factory=list)
    analysis_focus: List[str] = field(default_factory=list)
    generation: int = 0
    fitness_history: List[float] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self):
        return {
            "system_prompt": self.system_prompt,
            "pipeline_steps": self.pipeline_steps,
            "tools_enabled": self.tools_enabled,
            "analysis_focus": self.analysis_focus,
            "generation": self.generation,
        }

    def to_prompt_repr(self):
        d = self.to_dict()
        d["system_prompt"] = (
            d["system_prompt"][:500] + "..."
            if len(d["system_prompt"]) > 500
            else d["system_prompt"]
        )
        return json.dumps(d, indent=2)

    def update_from_dict(self, data: dict):
        if "system_prompt" in data and len(data["system_prompt"]) > 50:
            self.system_prompt = data["system_prompt"]
        if "pipeline_steps" in data:
            self.pipeline_steps = data["pipeline_steps"]
        if "tools_enabled" in data:
            self.tools_enabled = data["tools_enabled"]
        if "analysis_focus" in data:
            self.analysis_focus = data["analysis_focus"]
        if "changes_rationale" in data:
            self.rationale = data["changes_rationale"]
        self.generation += 1

    def apply_incremental_mutation(self, data: dict, *, valid_tools: set[str]) -> bool:
        """
        Apply a narrow mutation: tool add/remove, prompt append, focus add/remove,
        optional full pipeline replacement. Returns True if anything changed.
        """
        changed = False
        if data.get("changes_rationale"):
            self.rationale = str(data["changes_rationale"])

        tools = list(self.tools_enabled)
        for r in data.get("tools_remove") or []:
            if r in tools:
                tools.remove(r)
                changed = True
        for a in data.get("tools_add") or []:
            if a in valid_tools and a not in tools:
                tools.append(a)
                changed = True
        if changed:
            self.tools_enabled = tools

        append = (data.get("system_prompt_append") or "").strip()
        if append:
            self.system_prompt = (self.system_prompt + "\n\n" + append).strip()
            changed = True

        focus = list(self.analysis_focus)
        focus_changed = False
        for r in data.get("analysis_focus_remove") or []:
            if r in focus:
                focus.remove(r)
                focus_changed = True
        for a in data.get("analysis_focus_add") or []:
            if a not in focus:
                focus.append(a)
                focus_changed = True
        if focus_changed:
            self.analysis_focus = focus
            changed = True

        if data.get("pipeline_steps_replace"):
            self.pipeline_steps = list(data["pipeline_steps_replace"])
            changed = True

        return changed

    def record_fitness(self, score: float):
        self.fitness_history.append(round(score, 4))

