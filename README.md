# harbor-strands

Harbor **installed agent** integration for [Strands Agents](https://strandsagents.com/). Run [Terminal Bench](https://github.com/laude-institute/harbor) / Harbor tasks with a Strands agent that uses the **`shell` tool** inside each task container.

This package implements Harbor’s [Pattern A (installed agent)](https://github.com/laude-institute/harbor): Strands is installed into the sandbox at trial time, then executes the task `instruction.md` via LiteLLM-backed models.

## How it works

```
Host (harbor CLI + harbor-strands)
  │
  ├─ harbor run --agent-import-path harbor_strands.installed_agent:StrandsInstalledAgent
  │
  └─ For each trial:
       1. Build task image (task/environment/Dockerfile)
       2. StrandsInstalledAgent.install()
            • apt/apk: python3, pip, venv
            • venv at /installed-agent/venv
            • pip install strands-agents + strands-agents-tools
            • upload runner.py → /installed-agent/strands_runner.py
       3. StrandsInstalledAgent.run(instruction)
            • LiteLLM model + shell tool
            • API keys forwarded from host
       4. Harbor verifier (tests/test.sh) → reward.txt
```

| Component | Location |
|-----------|----------|
| Harbor agent class | `harbor_strands/installed_agent.py` — `StrandsInstalledAgent` |
| In-container entrypoint | `harbor_strands/runner.py` |
| Agent name (Harbor) | `strands` |

## Requirements

- Python **3.10+**
- **Docker** (Harbor’s default environment)
- API key(s) for your chosen model provider
- A directory of Harbor tasks (e.g. [`../selected_tasks/`](../selected_tasks/))

## Installation

```bash
cd harbor-strands
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

Verify:

```bash
harbor --version
python -c "from harbor_strands import StrandsInstalledAgent; print(StrandsInstalledAgent.name())"
# strands
```

`pip install -e .` pulls in **Harbor**, **strands-agents** (with LiteLLM + Anthropic extras), and **strands-agents-tools**.

## Quick start

1. **API keys** — create a `.env` on the host (do not commit it):

   ```bash
   # selected_tasks/.env example
   ANTHROPIC_API_KEY=sk-ant-...
   OPENROUTER_API_KEY=sk-or-...
   ```

2. **Run a job** against the task dataset:

   ```bash
   source .venv/bin/activate

   harbor run \
     --path /path/to/selected_tasks \
     --agent-import-path harbor_strands.installed_agent:StrandsInstalledAgent \
     --env-file /path/to/selected_tasks/.env \
     --model anthropic/claude-opus-4-6 \
     --n-attempts 5 \
     --n-concurrent 5 \
     --jobs-dir ./jobs_new \
     --job-name strands_claude_opus_pass5 \
     -y
   ```

3. **Results** — under `jobs_new/<job-name>/`:
   - `result.json` — aggregate pass@k, rewards, errors
   - `<task>__<trial-id>/` — per-trial logs, agent output, `verifier/reward.txt`

## Harbor CLI reference

### Required flags for Strands

| Flag | Value |
|------|--------|
| `--path` / `-p` | Local task dataset directory |
| `--agent-import-path` | `harbor_strands.installed_agent:StrandsInstalledAgent` |
| `--model` / `-m` | Provider-qualified id, e.g. `anthropic/claude-opus-4-6` |
| `--env-file` | Path to `.env` with API keys |

Do **not** use `--agent terminus-2` when running Strands; use `--agent-import-path` instead.

### Common options

| Flag | Description |
|------|-------------|
| `--n-attempts` / `-k` | Attempts per task (pass@k) |
| `--n-concurrent` / `-n` | Parallel trials (default 4) |
| `--jobs-dir` / `-o` | Output directory (default `jobs`) |
| `--job-name` | Job folder name |
| `--include-task-name` / `-i` | Run only named task(s) |
| `--exclude-task-name` / `-x` | Skip task(s) |
| `-y` | Non-interactive confirm |

### Smoke test (single task)

```bash
harbor run \
  --path /path/to/selected_tasks \
  --include-task-name log_level_counter \
  --agent-import-path harbor_strands.installed_agent:StrandsInstalledAgent \
  --env-file /path/to/selected_tasks/.env \
  --model anthropic/claude-opus-4-6 \
  --n-attempts 1 \
  --n-concurrent 1 \
  --jobs-dir ./jobs_new \
  --job-name strands_smoke \
  -y
```

### pass@16 example (OpenRouter)

```bash
harbor run \
  --path /path/to/selected_tasks \
  --agent-import-path harbor_strands.installed_agent:StrandsInstalledAgent \
  --env-file /path/to/selected_tasks/.env \
  --model openrouter/qwen/qwen3-32b \
  --n-attempts 16 \
  --n-concurrent 16 \
  --jobs-dir ./jobs_new \
  --job-name strands_qwen3_pass16 \
  -y
```

### Resume failed trials

```bash
harbor job resume \
  --job-path ./jobs_new/<job-name> \
  --filter-error-type RuntimeError \
  --filter-error-type BadRequestError \
  -y
```

## Models and API keys

Models must use Harbor/LiteLLM **`provider/model`** form:

| Provider | Example |
|----------|---------|
| Anthropic | `anthropic/claude-opus-4-6` |
| OpenRouter | `openrouter/qwen/qwen3-32b` |

`StrandsInstalledAgent` resolves the required env var names from the model id (via Harbor) and passes them into the container. Missing keys fail fast before the agent runs.

Typical env vars:

- `ANTHROPIC_API_KEY` — Anthropic models
- `OPENROUTER_API_KEY` — OpenRouter models

Pass keys with `--env-file` or export them in your shell before `harbor run`.

## Task dataset

The companion dataset in this monorepo is [`../selected_tasks/`](../selected_tasks/) (20 tasks). See that README for the task catalog and layout.

Harbor `fix-*` tasks may declare:

```toml
[task]
name = "selected-tasks/<task-directory-name>"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|----------------|-----|
| `Model must be provider/model` | `--model` missing or wrong format | Use e.g. `anthropic/claude-opus-4-6` |
| `Missing API key env var(s)` | Key not on host | Add to `.env` and `--env-file` |
| `externally-managed-environment` during install | PEP 668 on task image | Already handled: agent uses `/installed-agent/venv` |
| Docker build `RuntimeError` | Bad Dockerfile pins | Fix task `environment/Dockerfile` |
| `BadRequestError` / low credits | Anthropic billing | Top up credits; `harbor job resume` |
| Push rejected / unrelated | Git remote | See `selected_tasks` repo docs |

Agent stdout/stderr is tee’d to `/logs/agent/strands-<id>.log` inside the trial container.

## Development

Project layout:

```
harbor-strands/
├── harbor_strands/
│   ├── __init__.py
│   ├── installed_agent.py   # StrandsInstalledAgent (Harbor BaseInstalledAgent)
│   └── runner.py              # In-container Strands + shell
├── pyproject.toml
└── README.md
```

Edit `installed_agent.py` or `runner.py`, then re-run `pip install -e .` if needed. No separate publish step for local Harbor runs.

To add tools beyond `shell`, extend `runner.py` (e.g. import more tools from `strands_tools` and pass them to `Agent(..., tools=[...])`).

## Related

- [Harbor](https://github.com/laude-institute/harbor) — benchmark runner
- [Strands Agents](https://strandsagents.com/) — agent framework
- [`../selected_tasks/README.md`](../selected_tasks/README.md) — task list and dataset-specific notes

## License

Follow Harbor and Strands upstream licenses for dependencies. Task content in `selected_tasks/` retains per-task attribution in each `task.toml`.
# harbor-strands-agent
