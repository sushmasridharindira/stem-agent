# Stem Agent for Code Quality Assurance

**Author:** Sushma Sridhar Indira  
**Task:** Build a “stem” agent that shapes itself for one kind of job—not one bot you hand-build for every task.

---

## 1. What I think they wanted

They do **not** want one agent that does everything. You start simple, point it at a **type** of work, use feedback, and end with something **more focused**. New task class → start fresh, not the same agent with patches.

I picked **Python code quality** because I could **score** it honestly: a small set is not “the real world,” but it supports a clear before/after story.

---

## 2. What I picked

The benchmark is Python-only, but I tried to keep the examples close to what review actually looks like: security-leaning patterns, logic mistakes, threading and async hazards, and a few data-flow issues. The set is still small; the point is to show a full stem lifecycle, not to claim coverage of every bug class in the wild.

The implementation is a **chain of LLM calls**: a quick “what is this task class?” pass, then a first concrete agent configuration, then grading, then small corrective edits until the scores stop moving. The agent can also invoke **real helpers** that ship in this repo—AST walks, regex-based pattern checks, and a few security-style scanners. Those functions run on the snippet and return JSON that is pasted into the model’s context. They are not placeholder tool names; without them, “tools_enabled” would be meaningless.

**Grading** is strict on format: the model must return valid JSON, and each issue must use a `type` string from a fixed taxonomy that matches the labels. If the reply is not parseable JSON, that example counts as predicting nothing. That makes the score easy to audit; it also punishes sloppy formatting.

**Data splits** follow the usual rule of thumb. **Train** tells the evolution step which cases were missed so it can propose fixes. **Validation** is the gate: a candidate genome is accepted or rejected there. **Test** is reserved for the headline before/after numbers and is never used to decide whether a mutation lives. If I optimized on test, the write-up would be cheating myself.

**Relation to APE and DSPy.** Prompt optimization and self-improving LM pipelines are established lines of work—**Zhou et al. (2023)** (“Large Language Models Are Human-Level Prompt Engineers,” APE, ICLR 2023) and **Khattab et al. (2024)** (“DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines,” ICLR 2024) are the references readers will recognize. Both are broadly about **turning feedback into better prompts or better composed programs of model calls.** What I tried to do differently is **structural**: **germination** and **differentiation** run **before** the evaluator has produced any fitness score at all. The system first sketches how the **task class** is usually framed (germination), then commits to an initial architecture—prompt, tools, pipeline shape, focus (differentiation), and only **then** does the loop see labeled scores and start **evolution**. So the “stem” metaphor is not just marketing: it is an explicit ordering—**domain modeling and specialization first, metric-driven improvement second.** DSPy-style setups still assume you are compiling or tuning a pipeline in the presence of signal; here, two full phases exist **without** that signal. Whether that ordering pays off is an empirical question; on my held-out test run it did not beat a tiny baseline, but the **design intent** is that this is not the same problem statement as “optimize this prompt given a metric from day one.”

---

## 3. How the steps work

**Germination** is one API call that returns structured JSON about how code review is typically approached—subproblems, failure modes, and similar. It is not literature search; it is a cheap way to give the next step a shared vocabulary about the task **class**.

**Differentiation** consumes that sketch and outputs the first real **genome**: system prompt, which tools to turn on, an ordered pipeline description, and what the agent should emphasize when it reads code.

**Evaluation** optionally runs the enabled tools, then asks the model for a single JSON object `{"issues":[...]}`. Predicted issue types are matched against the gold labels; I report precision, recall, and F1.

**Evolution** runs when train errors pile up. Another model call proposes **narrow** mutations—add or remove a tool, append a short block to the prompt, adjust focus—because unconstrained full rewrites were unstable in my early attempts.

**Stabilization** stops the loop when train scores plateau, a generation limit hits, or the trajectory looks unhealthy.

The **safety rule** throughout evolution is unchanged: I only adopt a candidate if **validation** F1 improves by at least a set margin **and** **train** F1 does not worsen beyond a tolerance. Without that, the system happily accepted edits that **felt** like progress but hurt the score.

---

## 4. Results and why recall dropped

The splits are 14 train, 8 validation, and 12 test examples—small on purpose, but large enough to separate “did the machinery run?” from “did I get lucky once?”

The **baseline** is a very short generic reviewer prompt with **no** tools. **After maturation** means the best genome the loop returns when stabilization fires (here, still the post-differentiation configuration, because no mutation was accepted).

All numbers in the table are **test-set** only, API seed **42**, model `gpt-4o`, taken from `results.json`:

| | Precision | Recall | F1 |
|--|-----------|--------|-----|
| Baseline | 0.643 | 0.750 | **0.692** |
| After maturation | 0.750 | 0.500 | **0.600** |
| Change | +0.107 | −0.250 | **−0.092** |

**Why recall fell:** I re-ran baseline vs evolved on the test split (same seed) and compared JSON. Examples:

- **test_01:** gold `off_by_one`; baseline said `off_by_one`; evolved said `logic_error` → **wrong rubric label**, same bug.
- **test_08:** baseline `async_race`; evolved **`issues: []`**.
- **test_09:** baseline included `time_of_check`; evolved only **`resource_leak`** on `open()`—tools + long QA prompt pull toward file-handle noise; **TOCTOU label dropped**.

In my **saved** full run, **test_12** also flipped (flow/`logic_error`). Replays can swap **which** id breaks; the **shape** is the same: fewer issues, wrong type, or silence where the short baseline still matched gold.

So: specialized ≠ better for this score—**pickier**, **misaligned with taxonomy**, sometimes **tool-distracted**. Train was strong (0.774), val rose toward ~0.71 mid-loop; **test** did not follow.

---

## 5. What happened in this run

Evolution proposed two mutations; both were **rejected**. The first looked like a small validation gain (on the order of +0.01) but still failed the acceptance rule I coded—likely floating-point edge cases or a picky threshold, not something I dug into before the deadline. The second candidate clearly hurt validation (around −0.11), so the gate did what it was supposed to do.

**Stabilization** then ended the loop after **three** generations scored on **train**. The stop condition only watches the **train** curve: roughly “no meaningful train gain for two rounds in a row.” It does **not** consult validation or test. So the experiment can look “finished” on paper while the held-out test score is still worse than baseline—which is exactly what happened here.

The genome never moved past the differentiated setup (`ast_analyzer`, `pattern_matcher`, `security_scanner`). Nothing evolution proposed was kept.

---

## 6. Surprises and limits

I did not expect the **minimal baseline** to beat the richer, tool-backed agent on **test**. Germination produces text that **sounds** expert; the score still comes down to differentiation, the tools, and what the rubric rewards.

The metric is **label agreement**, not a claim about deep understanding. In earlier iterations, evolution without a validation gate made flashy edits that regressed scores; adding the gate fixed the **integrity of the loop**, but it does not guarantee a **win** on test. A single seed is one draw from a noisy process; more seeds would cost more API calls but would say more.

---

## 7. If I had more time

I would run **multiple seeds** and report spread, not just one lucky or unlucky draw. I would also **ablate** the pipeline (e.g. evolution off, only germination + differentiation) and try different validation thresholds. Finally, I would grow the benchmark from **real** pull-request snippets where possible, and hand-label a few dozen outputs to see how far taxonomy F1 is from “would I trust this in review?”

---

## 8. Closing

This is still not a universal agent. It is a concrete stem-style pipeline that **tries** to specialize and, on my reported test split, **lost** to the baseline. I am submitting that outcome anyway because the brief emphasizes the **path**—including runs that do not vindicate every design choice.

---

## Setup

```bash
cd "stem Agent"
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# OPENAI_API_KEY in .env (see .env.example)
python run_experiment.py   # optional: --seeds 5 --seed-base 42
```

Output: terminal log + `results.json`.
