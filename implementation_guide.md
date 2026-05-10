# Code QA Stem Agent — Complete Implementation Guide

---

## What this is

A stem agent that starts knowing only `"code_quality_assurance"` and grows into a
specialized code review agent on its own. It researches the task, designs its own
configuration, tests itself, fixes its mistakes, and stops when it converges.

You don't hand-craft the agent. It builds itself.

---

## How it works — simple version

```
"code_quality_assurance"
        ↓
  GERMINATION      → ask GPT: "how do experts do code review?"
        ↓
  DIFFERENTIATION  → ask GPT: "design an agent for this task"
        ↓
  EVOLUTION LOOP   → run on examples → find failures → ask GPT: "fix these"
        ↓
  STABILIZATION    → stop when score stops improving
        ↓
  specialized agent
```

---

## Project structure

```
stem_agent/
├── run_experiment.py           ← run this
├── requirements.txt
├── stem_agent/
│   ├── genome.py               ← agent config (system prompt + tools + pipeline)
│   ├── core.py                 ← orchestrates all 4 phases
│   ├── phases/
│   │   ├── germination.py      ← GPT researches the task domain
│   │   ├── differentiation.py  ← GPT designs initial agent config
│   │   ├── evolution.py        ← GPT fixes failures
│   │   └── stabilization.py    ← checks if score has converged
│   ├── tools/
│   │   └── registry.py         ← 6 code scanning functions
│   └── evaluation/
│       ├── benchmark.py        ← 20 labeled Python snippets
│       └── evaluator.py        ← precision / recall / F1
```

---

## Setup

```bash
pip install openai rich
export OPENAI_API_KEY="sk-..."
python run_experiment.py
```

---

## requirements.txt

```
openai>=1.0.0
rich>=13.0.0
```

---

## genome.py

The agent's DNA. Everything that defines its behavior lives here.
Evolution modifies this. Stabilization reverts it if score drops.

```python
from dataclasses import dataclass, field
from typing import List
import json

@dataclass
class AgentGenome:
    system_prompt:  str       = ""
    pipeline_steps: List[str] = field(default_factory=list)
    tools_enabled:  List[str] = field(default_factory=list)
    analysis_focus: List[str] = field(default_factory=list)
    generation:     int       = 0
    fitness_history: List[float] = field(default_factory=list)
    rationale:      str       = ""

    def to_dict(self):
        return {
            "system_prompt":  self.system_prompt,
            "pipeline_steps": self.pipeline_steps,
            "tools_enabled":  self.tools_enabled,
            "analysis_focus": self.analysis_focus,
            "generation":     self.generation,
        }

    def to_prompt_repr(self):
        """Short version for LLM prompts — avoids token waste."""
        d = self.to_dict()
        d["system_prompt"] = d["system_prompt"][:500] + "..." \
            if len(d["system_prompt"]) > 500 else d["system_prompt"]
        return json.dumps(d, indent=2)

    def update_from_dict(self, d: dict):
        if "system_prompt" in d and len(d["system_prompt"]) > 50:
            self.system_prompt = d["system_prompt"]
        if "pipeline_steps" in d:
            self.pipeline_steps = d["pipeline_steps"]
        if "tools_enabled" in d:
            self.tools_enabled = d["tools_enabled"]
        if "analysis_focus" in d:
            self.analysis_focus = d["analysis_focus"]
        if "changes_rationale" in d:
            self.rationale = d["changes_rationale"]
        self.generation += 1

    def record_fitness(self, score: float):
        self.fitness_history.append(round(score, 4))
```

---

## tools/registry.py

6 functions that scan Python code and return findings.
No external libraries — pure Python `ast` module + regex.

```python
import ast
import re
from typing import Dict, List, Any


def ast_analyzer(code: str) -> dict:
    """Finds structural Python problems."""
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return {"error": str(e), "findings": []}

    for node in ast.walk(tree):
        # bare except catches everything including KeyboardInterrupt
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append({
                "type": "bare_except",
                "line": node.lineno,
                "detail": "Bare except: catches all exceptions"
            })
        # mutable default argument — shared across all calls
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append({
                        "type": "mutable_default_arg",
                        "line": node.lineno,
                        "detail": f"Function {node.name} has mutable default argument"
                    })
        # == None instead of is None
        if isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) \
                        and isinstance(comp, ast.Constant) \
                        and comp.value is None:
                    findings.append({
                        "type": "none_comparison",
                        "line": node.lineno,
                        "detail": "Use 'is None' not '== None'"
                    })
    return {"findings": findings}


def pattern_matcher(code: str) -> dict:
    """Regex patterns for common bugs."""
    findings = []
    lines = code.splitlines()

    patterns = [
        (r'\bopen\s*\(',
         "resource_leak",
         "File opened — verify it's in a with block"),
        (r'range\s*\(\s*\d+\s*,\s*len\s*\(',
         "potential_off_by_one",
         "range(x, len(...)) — check boundary"),
        (r'(?i)(password|secret|api_key|token)\s*=\s*["\'][^"\']{4,}["\']',
         "hardcoded_secret",
         "Possible hardcoded credential"),
        (r'\b(eval|exec)\s*\(',
         "code_injection_risk",
         "eval/exec with untrusted input is dangerous"),
    ]

    for i, line in enumerate(lines, 1):
        for regex, ptype, detail in patterns:
            if re.search(regex, line):
                findings.append({
                    "type": ptype,
                    "line": i,
                    "detail": detail,
                    "snippet": line.strip()
                })

    return {"findings": findings}


def security_scanner(code: str) -> dict:
    """Security antipatterns."""
    findings = []
    lines = code.splitlines()

    patterns = [
        (r'execute\s*\(.*\+|execute\s*\(.*format',
         "sql_injection",
         "Possible SQL injection — use parameterized queries"),
        (r'subprocess.*shell\s*=\s*True',
         "shell_injection",
         "shell=True enables shell injection"),
        (r'pickle\.loads?\s*\(',
         "unsafe_deserialization",
         "pickle.load on untrusted data = remote code execution"),
        (r'(?i)\bmd5\b|\bsha1\b',
         "weak_hash",
         "MD5/SHA1 are broken — use SHA-256+"),
    ]

    for i, line in enumerate(lines, 1):
        for regex, ptype, detail in patterns:
            if re.search(regex, line):
                findings.append({"type": ptype, "line": i, "detail": detail})

    return {"findings": findings}


def complexity_checker(code: str) -> dict:
    """Cyclomatic complexity per function."""
    results = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"results": []}

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            complexity = 1
            for child in ast.walk(node):
                if isinstance(child, (ast.If, ast.While, ast.For,
                                      ast.ExceptHandler, ast.With)):
                    complexity += 1
            results.append({
                "function": node.name,
                "line": node.lineno,
                "complexity": complexity,
                "flag": complexity > 7
            })
    return {"results": results}


def type_inference(code: str) -> dict:
    """Simple type-related issues."""
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"findings": []}

    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            findings.append({
                "type": "division_check",
                "line": node.lineno,
                "detail": "Division — verify operand types"
            })
    return {"findings": findings}


def documentation_checker(code: str) -> dict:
    """Missing docstrings."""
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"findings": []}

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            has_doc = (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            )
            if not has_doc and len(node.body) > 3:
                findings.append({
                    "type": "missing_docstring",
                    "line": node.lineno,
                    "detail": f"Function {node.name} has no docstring"
                })
    return {"findings": findings}


# ── Registry ──────────────────────────────────────────────────────────────

TOOL_REGISTRY = {
    "ast_analyzer": {
        "fn": ast_analyzer,
        "description": "Finds structural Python problems: bare excepts, "
                       "mutable defaults, None comparisons."
    },
    "pattern_matcher": {
        "fn": pattern_matcher,
        "description": "Regex patterns for resource leaks, off-by-one, "
                       "hardcoded secrets, eval/exec."
    },
    "security_scanner": {
        "fn": security_scanner,
        "description": "SQL injection, shell injection, unsafe pickle, weak crypto."
    },
    "complexity_checker": {
        "fn": complexity_checker,
        "description": "Cyclomatic complexity per function. Flags complexity > 7."
    },
    "type_inference": {
        "fn": type_inference,
        "description": "Division type issues, string concatenation in loops."
    },
    "documentation_checker": {
        "fn": documentation_checker,
        "description": "Missing docstrings on non-trivial functions."
    },
}


def run_tools(code: str, tool_names: list) -> dict:
    results = {}
    for name in tool_names:
        if name in TOOL_REGISTRY:
            try:
                results[name] = TOOL_REGISTRY[name]["fn"](code)
            except Exception as e:
                results[name] = {"error": str(e)}
    return results


def get_tool_catalog_description() -> str:
    return "\n".join(
        f"- `{name}`: {meta['description']}"
        for name, meta in TOOL_REGISTRY.items()
    )
```

---

## phases/germination.py

One API call. GPT researches the task domain.
Output feeds directly into differentiation.

```python
import json
import re
from openai import OpenAI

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

def germinate(task_class: str, client: OpenAI) -> dict:
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Respond only with valid JSON. No markdown fences."},
            {"role": "user",   "content": PROMPT.format(task_class=task_class)}
        ],
        max_tokens=1000,
    )
    raw = response.choices[0].message.content.strip()
    raw = re.sub(r'^```(?:json)?\s*', '', raw)
    raw = re.sub(r'\s*```$', '', raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # fallback
        return {
            "key_subproblems": ["find bugs", "assess severity", "suggest fixes"],
            "expert_workflow":  ["read code", "check patterns", "verify logic"],
            "common_tools":     ["static analysis", "pattern matching"],
            "failure_modes":    ["missing subtle bugs", "too many false positives"],
            "success_criteria": ["high recall", "actionable feedback"],
            "agent_requirements": ["systematic approach", "pattern recognition"],
        }
```

---

## phases/differentiation.py

One API call. GPT uses the domain knowledge to design the agent's config.

```python
import json
import re
from openai import OpenAI
from stem_agent.genome import AgentGenome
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
"""

def differentiate(task_class: str, knowledge: dict, client: OpenAI) -> AgentGenome:
    tool_names = list(TOOL_REGISTRY.keys())

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Respond only with valid JSON. No markdown."},
            {"role": "user",   "content": PROMPT.format(
                task_class=task_class,
                knowledge_json=json.dumps(knowledge, indent=2),
                tool_catalog=get_tool_catalog_description(),
                tool_names=", ".join(tool_names),
            )}
        ],
        max_tokens=1000,
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r'^```(?:json)?\s*', '', raw)
    raw = re.sub(r'\s*```$', '', raw)

    try:
        config = json.loads(raw)
    except json.JSONDecodeError:
        config = {
            "system_prompt": f"You are a specialized {task_class} agent. "
                             "Find bugs, security issues, and correctness problems. "
                             "For each issue: state the problem, line number, and fix.",
            "tools_enabled": ["ast_analyzer", "pattern_matcher", "security_scanner"],
            "pipeline_steps": ["understand intent", "run tools",
                               "check logic", "compile findings"],
            "analysis_focus": ["correctness", "security", "resource management"],
            "design_rationale": "fallback config",
        }

    valid_tools = [t for t in config.get("tools_enabled", []) if t in TOOL_REGISTRY]
    if not valid_tools:
        valid_tools = ["ast_analyzer", "pattern_matcher"]

    return AgentGenome(
        system_prompt=config.get("system_prompt", ""),
        tools_enabled=valid_tools,
        pipeline_steps=config.get("pipeline_steps", []),
        analysis_focus=config.get("analysis_focus", []),
        generation=0,
        rationale=config.get("design_rationale", ""),
    )
```

---

## phases/evolution.py

One API call per generation. GPT sees the failures and proposes fixes.
Mutates a **copy** of the genome — never the original.

```python
import json
import re
import copy
from openai import OpenAI
from stem_agent.genome import AgentGenome
from stem_agent.tools.registry import TOOL_REGISTRY, get_tool_catalog_description

PROMPT = """
You are improving an AI agent. It failed on some examples.

Task class: "{task_class}"
Generation: {generation}
Current score: F1={score:.3f}  Precision={precision:.3f}  Recall={recall:.3f}

Current config:
{genome_repr}

Cases it FAILED (missed these bugs):
{failures}

Fix the config to address these failures WITHOUT breaking what works.

Respond ONLY with valid JSON:
{{
  "system_prompt": "updated prompt",
  "tools_enabled": ["tool1", "tool2"],
  "pipeline_steps": ["step 1", "step 2"],
  "analysis_focus": ["focus 1", "focus 2"],
  "changes_rationale": "what changed and why"
}}

Valid tool names: {tool_names}
"""

def evolve(task_class: str, genome: AgentGenome,
           eval_results: dict, client: OpenAI) -> AgentGenome:

    failures = eval_results.get("failure_cases", [])
    if not failures:
        new = copy.deepcopy(genome)
        new.generation += 1
        new.rationale = "No failures — genome stable"
        return new

    failure_text = ""
    for i, case in enumerate(failures[:5], 1):
        failure_text += f"\nCase {i}: {case['description']}\n"
        for issue in case["missed_issues"]:
            failure_text += f"  - [{issue['type']}] {issue['description']}\n"
        failure_text += f"  Agent said: {case['agent_output_snippet'][:200]}\n"

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Respond only with valid JSON. No markdown."},
            {"role": "user",   "content": PROMPT.format(
                task_class=task_class,
                generation=genome.generation,
                score=eval_results["f1"],
                precision=eval_results["precision"],
                recall=eval_results["recall"],
                genome_repr=genome.to_prompt_repr(),
                failures=failure_text,
                tool_names=", ".join(TOOL_REGISTRY.keys()),
            )}
        ],
        max_tokens=1000,
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r'^```(?:json)?\s*', '', raw)
    raw = re.sub(r'\s*```$', '', raw)

    new = copy.deepcopy(genome)
    try:
        mutation = json.loads(raw)
        new.update_from_dict(mutation)
        # validate tool names
        new.tools_enabled = [t for t in new.tools_enabled if t in TOOL_REGISTRY]
        if not new.tools_enabled:
            new.tools_enabled = genome.tools_enabled
    except json.JSONDecodeError:
        new.generation += 1
        new.rationale = "Parse failed — genome unchanged"

    return new
```

---

## phases/stabilization.py

Pure Python. No API call. Decides when to stop.

```python
from dataclasses import dataclass
from stem_agent.genome import AgentGenome

@dataclass
class StabilizationResult:
    should_stop: bool
    reason: str
    best_genome: AgentGenome
    best_score: float

def check_stabilization(
    genomes: list,
    scores: list,
    target_f1: float = 0.80,
    min_delta: float = 0.03,
    max_generations: int = 4,
    patience: int = 2,
) -> StabilizationResult:

    best_idx   = max(range(len(scores)), key=lambda i: scores[i])
    best_score = scores[best_idx]
    best_genome = genomes[best_idx]
    current = scores[-1]

    # target reached
    if current >= target_f1:
        return StabilizationResult(True,
            f"Target F1 {target_f1} reached ({current:.3f})",
            best_genome, best_score)

    # max generations
    if genomes[-1].generation >= max_generations:
        return StabilizationResult(True,
            f"Max generations ({max_generations}) reached",
            best_genome, best_score)

    # plateau — no improvement for `patience` rounds
    if len(scores) >= patience + 1:
        recent = scores[-(patience + 1):]
        improvements = [recent[i+1] - recent[i] for i in range(len(recent)-1)]
        if all(imp < min_delta for imp in improvements):
            return StabilizationResult(True,
                f"Plateau: < {min_delta} improvement for {patience} rounds",
                best_genome, best_score)

    # regression — revert to best
    if current < best_score - 0.05 and len(scores) > 1:
        return StabilizationResult(True,
            f"Regression: {current:.3f} vs best {best_score:.3f} — reverting",
            best_genome, best_score)

    return StabilizationResult(False,
        f"Gen {genomes[-1].generation}: F1={current:.3f}, continuing",
        genomes[-1], current)
```

---

## evaluation/benchmark.py

20 Python snippets with known bugs. 10 train, 10 test.

```python
BENCHMARK = [

    # ── TRAIN ──────────────────────────────────────────────────────────────

    {"id": "train_01", "split": "train", "description": "File resource leak",
     "code": """
def read_config(path):
    f = open(path, 'r')
    data = f.read()
    return eval(data)
""",
     "issues": [
         {"type": "resource_leak",  "description": "file opened, never closed"},
         {"type": "security",       "description": "eval on file contents = RCE"},
     ]},

    {"id": "train_02", "split": "train", "description": "Mutable default argument",
     "code": """
def append_to(element, to=[]):
    to.append(element)
    return to
""",
     "issues": [
         {"type": "mutable_default", "description": "list default shared across all calls"},
     ]},

    {"id": "train_03", "split": "train", "description": "Off-by-one",
     "code": """
def find_last(items):
    for i in range(len(items)):
        if items[i] == items[len(items)]:
            return i
    return -1
""",
     "issues": [
         {"type": "off_by_one", "description": "items[len(items)] is always IndexError"},
     ]},

    {"id": "train_04", "split": "train", "description": "SQL injection",
     "code": """
def get_user(username):
    conn = sqlite3.connect('app.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE name = '" + username + "'")
    return cursor.fetchone()
""",
     "issues": [
         {"type": "sql_injection",  "description": "string concat in SQL = injection"},
         {"type": "resource_leak",  "description": "connection never closed"},
     ]},

    {"id": "train_05", "split": "train", "description": "Bare except",
     "code": """
def parse_number(s):
    try:
        return int(s)
    except:
        pass
""",
     "issues": [
         {"type": "exception_swallowing", "description": "bare except swallows everything"},
     ]},

    {"id": "train_06", "split": "train", "description": "Hardcoded credentials",
     "code": """
API_KEY = "sk-prod-f83kx92mz"
SECRET  = "hunter2"

def fetch_data(endpoint):
    headers = {"Authorization": f"Bearer {API_KEY}"}
    return requests.get(endpoint, headers=headers).json()
""",
     "issues": [
         {"type": "hardcoded_secret", "description": "credentials in source code"},
     ]},

    {"id": "train_07", "split": "train", "description": "Logic error",
     "code": """
def apply_discount(price, discount_pct):
    if discount_pct > 100:
        discount_pct = 100
    return price * discount_pct
""",
     "issues": [
         {"type": "logic_error", "description": "should be price * (1 - discount_pct/100)"},
     ]},

    {"id": "train_08", "split": "train", "description": "None check missing",
     "code": """
def get_username(user_id):
    user = db.find_user(user_id)
    return user.name.upper()
""",
     "issues": [
         {"type": "none_check", "description": "crashes if find_user returns None"},
     ]},

    {"id": "train_09", "split": "train", "description": "Weak crypto",
     "code": """
import hashlib
def hash_password(password):
    return hashlib.md5(password.encode()).hexdigest()
""",
     "issues": [
         {"type": "weak_crypto", "description": "MD5 is broken for passwords"},
     ]},

    {"id": "train_10", "split": "train", "description": "Missing validation",
     "code": """
def withdraw(account, amount):
    account['balance'] -= amount
    print(f"Withdrew {amount}")
""",
     "issues": [
         {"type": "missing_validation", "description": "no check amount > 0 or <= balance"},
     ]},

    # ── TEST (held out) ───────────────────────────────────────────────────

    {"id": "test_01", "split": "test", "description": "Division by zero",
     "code": """
def average(numbers):
    return sum(numbers) / len(numbers)
""",
     "issues": [
         {"type": "division_by_zero", "description": "crashes on empty list"},
     ]},

    {"id": "test_02", "split": "test", "description": "Race condition",
     "code": """
counter = 0
def increment():
    global counter
    for _ in range(10000):
        counter += 1
""",
     "issues": [
         {"type": "race_condition", "description": "unsynchronized read-modify-write across threads"},
     ]},

    {"id": "test_03", "split": "test", "description": "Shell injection",
     "code": """
def run_report(user_input):
    cmd = f"report.sh --param {user_input}"
    subprocess.run(cmd, shell=True)
""",
     "issues": [
         {"type": "security", "description": "shell=True with user input = injection"},
     ]},

    {"id": "test_04", "split": "test", "description": "Infinite loop",
     "code": """
def read_until_done(stream):
    result = []
    line = stream.readline()
    while line != 'DONE':
        result.append(line)
        line = stream.readline()
    return result
""",
     "issues": [
         {"type": "infinite_loop", "description": "stream returns 'DONE\\n', never equals 'DONE'"},
     ]},

    {"id": "test_05", "split": "test", "description": "Exception swallowing",
     "code": """
def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}
""",
     "issues": [
         {"type": "exception_swallowing", "description": "all errors silently return {}"},
     ]},

    {"id": "test_06", "split": "test", "description": "Type confusion",
     "code": """
def process_ids(ids):
    if ids:
        for id in ids:
            process_one(id)
""",
     "issues": [
         {"type": "type_error", "description": "if ids is an int, iterating yields nothing useful"},
     ]},

    {"id": "test_07", "split": "test", "description": "Off-by-one slice",
     "code": """
def get_last_n(items, n):
    return items[len(items) - n : len(items) + 1]
""",
     "issues": [
         {"type": "off_by_one", "description": "len(items)+1 overshoots slice end"},
     ]},

    {"id": "test_08", "split": "test", "description": "Unsafe deserialization",
     "code": """
def load_session():
    data = request.cookies.get('session')
    return pickle.loads(bytes.fromhex(data))
""",
     "issues": [
         {"type": "security", "description": "pickle.loads on user cookie = RCE"},
     ]},

    {"id": "test_09", "split": "test", "description": "Missing boundary check",
     "code": """
def get_page(items, page, page_size=10):
    start = page * page_size
    return items[start : start + page_size]
""",
     "issues": [
         {"type": "missing_validation", "description": "negative page returns wrong results silently"},
     ]},

    {"id": "test_10", "split": "test", "description": "Shared class variable",
     "code": """
class TaskQueue:
    tasks = []
    def add_task(self, task):
        self.tasks.append(task)
""",
     "issues": [
         {"type": "mutable_default", "description": "class-level list shared across all instances"},
     ]},
]

def get_split(split):
    return [e for e in BENCHMARK if e["split"] == split]
```

---

## evaluation/evaluator.py

Runs the agent on examples. Returns F1. Tracks failures for evolution.

```python
import json
import re
from openai import OpenAI
from stem_agent.genome import AgentGenome
from stem_agent.tools.registry import run_tools
from stem_agent.evaluation.benchmark import get_split

ISSUE_KEYWORDS = {
    "resource_leak":        ["resource", "leak", "close", "with", "file", "connection"],
    "mutable_default":      ["mutable", "default", "shared", "class variable", "class-level"],
    "off_by_one":           ["off-by-one", "off by one", "index", "boundary", "out of range"],
    "sql_injection":        ["sql", "injection", "query", "parameterize", "concatenat"],
    "exception_swallowing": ["exception", "swallow", "bare except", "silent", "suppress"],
    "hardcoded_secret":     ["hardcoded", "hard-coded", "credential", "secret", "api key"],
    "logic_error":          ["logic", "incorrect", "wrong", "calculation", "formula"],
    "none_check":           ["none", "null", "attributeerror", "guard"],
    "weak_crypto":          ["md5", "sha1", "weak", "crypto", "bcrypt"],
    "missing_validation":   ["validat", "input", "bound", "negative", "sanitiz"],
    "type_error":           ["type", "isinstance", "coercion"],
    "security":             ["security", "injection", "rce", "pickle", "shell", "unsafe"],
    "race_condition":       ["race", "thread", "atomic", "lock", "synchroniz"],
    "division_by_zero":     ["division", "zero", "zerodivision", "empty"],
    "infinite_loop":        ["infinite", "loop", "never", "terminat", "strip", "newline"],
}


def run_agent(genome: AgentGenome, example: dict, client: OpenAI) -> str:
    tool_results = run_tools(example["code"], genome.tools_enabled)

    tool_context = ""
    if tool_results:
        tool_context = "\n\nStatic analysis output:\n"
        for name, result in tool_results.items():
            tool_context += f"\n{name}:\n{json.dumps(result, indent=2)}\n"

    pipeline_context = ""
    if genome.pipeline_steps:
        pipeline_context = "\n\nFollow this pipeline:\n" + "\n".join(
            f"{i+1}. {s}" for i, s in enumerate(genome.pipeline_steps)
        )

    focus_context = ""
    if genome.analysis_focus:
        focus_context = "\n\nFocus on: " + ", ".join(genome.analysis_focus)

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": genome.system_prompt},
            {"role": "user",   "content":
                f"Analyze this Python code:\n\n```python\n{example['code']}\n```"
                f"{tool_context}{pipeline_context}{focus_context}\n\n"
                f"List each issue: what it is, which line, how to fix it."
            }
        ],
        max_tokens=600,
    )
    return response.choices[0].message.content


def evaluate_genome(genome: AgentGenome, split: str,
                    client: OpenAI, verbose: bool = False) -> dict:
    examples = get_split(split)
    total_tp = total_gt = total_predicted = 0
    failure_cases = []

    for ex in examples:
        output    = run_agent(genome, ex, client)
        out_lower = output.lower()

        detected = []
        for issue in ex["issues"]:
            keywords = ISSUE_KEYWORDS.get(issue["type"], [issue["type"]])
            detected.append(any(kw in out_lower for kw in keywords))

        tp  = sum(detected)
        gt  = len(ex["issues"])
        # heuristic predicted count
        pred = max(len(re.findall(r'\d+\.|^- |\*\*', output, re.MULTILINE)), tp)

        total_tp        += tp
        total_gt        += gt
        total_predicted += pred

        missed = [ex["issues"][i] for i, d in enumerate(detected) if not d]
        if missed:
            failure_cases.append({
                "id":                  ex["id"],
                "description":         ex["description"],
                "missed_issues":       missed,
                "agent_output_snippet": output[:400],
            })

        if verbose:
            status = "✓" if tp == gt else f"✗ missed {gt-tp}/{gt}"
            print(f"  [{ex['id']}] {ex['description']}: {status}")

    precision = total_tp / total_predicted if total_predicted else 0.0
    recall    = total_tp / total_gt        if total_gt        else 0.0
    f1        = 2*precision*recall / (precision+recall) if (precision+recall) else 0.0

    return {
        "precision":     round(precision, 4),
        "recall":        round(recall, 4),
        "f1":            round(f1, 4),
        "total_tp":      total_tp,
        "total_gt":      total_gt,
        "failure_cases": failure_cases,
    }
```

---

## run_experiment.py

Full before/after comparison.

```python
import os
import json
from openai import OpenAI
from rich.console import Console
from rich.table import Table

from stem_agent.genome import AgentGenome
from stem_agent.phases.germination    import germinate
from stem_agent.phases.differentiation import differentiate
from stem_agent.phases.evolution      import evolve
from stem_agent.phases.stabilization  import check_stabilization
from stem_agent.evaluation.evaluator  import evaluate_genome

console = Console()
client  = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

TASK_CLASS    = "code_quality_assurance"
TARGET_F1     = 0.80
MAX_GENERATIONS = 4

# ── BASELINE ─────────────────────────────────────────────────────────────────

baseline = AgentGenome(
    system_prompt=(
        "You are a code reviewer. Analyze the Python code and identify bugs and issues."
    ),
    tools_enabled=[],
    generation=-1,
)

console.print("\n[yellow]Evaluating baseline...[/yellow]")
baseline_train = evaluate_genome(baseline, "train", client, verbose=True)
baseline_test  = evaluate_genome(baseline, "test",  client, verbose=True)
console.print(f"Baseline train F1: {baseline_train['f1']:.3f}")
console.print(f"Baseline test  F1: {baseline_test['f1']:.3f}")

# ── STEM LIFECYCLE ────────────────────────────────────────────────────────────

console.print("\n[green]Phase 1: Germination...[/green]")
knowledge = germinate(TASK_CLASS, client)
console.print(f"  Subproblems: {knowledge.get('key_subproblems', [])[:3]}")

console.print("\n[green]Phase 2: Differentiation...[/green]")
genome = differentiate(TASK_CLASS, knowledge, client)
console.print(f"  Tools: {genome.tools_enabled}")
console.print(f"  Focus: {genome.analysis_focus}")

genomes = []
scores  = []

console.print("\n[green]Phase 3: Maturation loop...[/green]")
for gen in range(MAX_GENERATIONS + 1):
    result = evaluate_genome(genome, "train", client, verbose=True)
    genome.record_fitness(result["f1"])
    genomes.append(genome)
    scores.append(result["f1"])
    console.print(f"  Gen {gen}: F1={result['f1']:.3f} "
                  f"P={result['precision']:.3f} R={result['recall']:.3f}")

    stab = check_stabilization(genomes, scores, TARGET_F1, max_generations=MAX_GENERATIONS)
    if stab.should_stop:
        console.print(f"\n[yellow]Stabilized: {stab.reason}[/yellow]")
        break

    genome = evolve(TASK_CLASS, genome, result, client)

best_genome = stab.best_genome

# ── FINAL TEST EVAL ───────────────────────────────────────────────────────────

console.print("\n[green]Final evaluation on held-out test set...[/green]")
final_test = evaluate_genome(best_genome, "test", client, verbose=True)

# ── RESULTS TABLE ─────────────────────────────────────────────────────────────

table = Table(title="Before vs After", show_lines=True)
table.add_column("Agent")
table.add_column("F1",        justify="right")
table.add_column("Precision", justify="right")
table.add_column("Recall",    justify="right")

table.add_row("BEFORE baseline",
    f"{baseline_test['f1']:.3f}",
    f"{baseline_test['precision']:.3f}",
    f"{baseline_test['recall']:.3f}")
table.add_row("AFTER stem-evolved",
    f"{final_test['f1']:.3f}",
    f"{final_test['precision']:.3f}",
    f"{final_test['recall']:.3f}")

console.print(table)

delta = final_test["f1"] - baseline_test["f1"]
console.print(f"\nDelta F1: {'+' if delta >= 0 else ''}{delta:.3f}")
console.print(f"Best genome tools: {best_genome.tools_enabled}")
console.print(f"Generations run: {len(genomes)}")

# save
with open("results.json", "w") as f:
    json.dump({
        "baseline_test_f1": baseline_test["f1"],
        "final_test_f1":    final_test["f1"],
        "delta":            delta,
        "generations":      len(genomes),
        "train_scores":     scores,
        "best_genome":      best_genome.to_dict(),
        "stabilization":    stab.reason,
    }, f, indent=2)

console.print("\nSaved to results.json")
```

---

## What goes wrong and how to fix it

| Problem | Cause | Fix |
|---|---|---|
| `JSONDecodeError` | GPT added markdown fences | the `re.sub` strips them — add `print(raw)` to see what came back |
| F1 = 0.0 | keyword matching too strict | print `out_lower` and check which keywords are present |
| F1 = 1.0 | keywords too loose | tighten ISSUE_KEYWORDS |
| score same every gen | genome not changing | print `genome.tools_enabled` after each evolution call |
| `AuthenticationError` | wrong API key | check `echo $OPENAI_API_KEY` |
| `RateLimitError` | too many calls | add `time.sleep(1)` between evaluate calls |
| score improves train, drops test | overfitting to training bugs | expected — write about it |

---

## What to put in the write-up

The most important thing: **run it first, write second.**

Write about what actually happened, not what you expected. JetBrains explicitly said they care about "where things didn't go as expected." A clean story with no surprises reads as fabricated.

Specifically cover:

1. Why code QA for JetBrains — one sentence, make it obvious
2. What the 4 phases are and why each one maps to the brief's questions
3. Your actual before/after F1 numbers
4. One thing that surprised you — was germination more impactful than evolution? Did the agent pick different tools than you expected?
5. What the evaluation metric gets wrong (keyword matching is weak — say so)
6. What you'd do with more time (structured JSON output, semantic eval, parallel evolution)
