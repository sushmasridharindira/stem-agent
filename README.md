# Self-specializing code QA agent (internship submission)

Python project: a minimal agent for the **code quality assurance** task class that runs **germination → differentiation → evaluation → evolution → stabilization**, with train / validation / test splits and a JSON taxonomy score.

**Public repo:** [github.com/sushmasridharindira/stem-agent](https://github.com/sushmasridharindira/stem-agent)

**Write-up:** see `WRITEUP.md` (or plain `WRITEUP.txt`).  
**Longer build / design notes:** see `implementation_guide.md`.  
**Example output shape:** see `results.example.json` (your local `results.json` is gitignored and is recreated when you run the experiment).

---

## What you need

- **Python 3.11+** (3.13 tested)
- An **OpenAI API key** with access to the chat model you use (default **`gpt-4o`**)
- Internet access for API calls

---

## Quick start

```bash
git clone https://github.com/sushmasridharindira/stem-agent.git
cd stem-agent

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env: set OPENAI_API_KEY=sk-...  (no quotes)

python run_experiment.py
```

Optional multi-seed run (more API cost):

```bash
python run_experiment.py --seeds 5 --seed-base 42
```

**Outputs:** Rich table in the terminal and **`results.json`** in the project root.

---

## Environment variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `OPENAI_API_KEY` | Yes (unless using a local proxy that accepts a dummy key) | OpenAI API authentication |
| `OPENAI_BASE_URL` | No | OpenAI-compatible API base URL (e.g. local proxy) |
| `STEM_CHAT_MODEL` | No | Chat model id (default `gpt-4o`) |

---

## Project layout

```
run_experiment.py          # Entry point
requirements.txt
.env.example               # Copy to .env; never commit .env
stem_agent/
  genome.py                # Agent config ("genome")
  llm.py                     # Model id + API seed helper
  phases/                    # germination, differentiation, evolution, stabilization
  evaluation/                # benchmark.py, evaluator.py
  tools/registry.py         # Static analysis helpers
WRITEUP.md / WRITEUP.txt     # Submission write-up
results.example.json        # Example metrics file (shape reference)
```

---

## Verify it runs

1. `pip install -r requirements.txt` succeeds.  
2. `python run_experiment.py` completes without errors (expect several minutes and many API calls).  
3. `results.json` appears with `aggregate` and `per_seed` sections.

If something fails, check that `OPENAI_API_KEY` is set and that the model id in `STEM_CHAT_MODEL` is available on your account.

---

## License / use

Submitted for evaluation; adjust as needed for your own reuse.
