# AI Payment Investigation Assistant

A learning project: a Python assistant that investigates failed payments, retrieves
transaction details, diagnoses likely failure causes and recommends actions. Every
state-changing action requires human approval. **Synthetic data only.**

## Setup (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Run checks

```powershell
pytest
ruff check .
ruff format --check .
```

## Configuration

Copy `.env.example` to `.env`. The Claude model is set with `CLAUDE_MODEL`
(default `claude-opus-5-5`); see `src/payment_assistant/config.py`.

## Roadmap

M0 scaffolding → M1 domain + rules → M2 FastAPI → M3 Claude API →
M4 agent loop → M5 RAG → M6 MCP. See `CLAUDE.md` for details.
