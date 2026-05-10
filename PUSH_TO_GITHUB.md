# Push this project to GitHub (one-time)

Do this on your machine after you are happy with the repo contents.

## 1. Create an empty repository on GitHub

- GitHub → **New repository**
- Name it e.g. `stem-agent-code-qa` (any name is fine)
- **Do not** add a README or `.gitignore` there (this project already has them)
- Copy the HTTPS or SSH URL GitHub shows, e.g. `https://github.com/YOUR_USERNAME/stem-agent-code-qa.git`

## 2. In this folder, run Git

```bash
cd "/path/to/stem Agent"    # or rename folder to stem-agent first (no space)

git init
git add .
git status                  # confirm .env and .venv are NOT listed
git commit -m "Initial commit: self-specializing code QA agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

If GitHub asks you to log in, use a **personal access token** (HTTPS) or your SSH key (SSH).

## 3. Double-check before sharing

- [ ] `.env` is **not** on GitHub (only `.env.example`)
- [ ] No API keys in `WRITEUP.md` or anywhere in the repo
- [ ] `README.md` quick start works on a fresh clone

## 4. Share with reviewers

Send them the repo URL and say: clone → follow **README.md** → set `OPENAI_API_KEY` in `.env` → `python run_experiment.py`.
