# skillforge

Turn a CLI, a `docker-compose.yml`, an OpenAPI/Swagger spec or a docs page into a
token-lean [Agent Skill](https://agentskills.io).

## Install

```bash
uv tool install .      # or: pipx install .
```

## Configure

| Provider   | Required                                                  |
|------------|-----------------------------------------------------------|
| Anthropic  | `ANTHROPIC_API_KEY`                                       |
| OpenAI     | `OPENAI_API_KEY`, `SKILLFORGE_MODEL`                      |
| OpenRouter | `OPENROUTER_API_KEY`, `SKILLFORGE_MODEL`                  |
| Ollama     | `SKILLFORGE_PROVIDER=ollama`, `SKILLFORGE_MODEL`          |

Optional: `SKILLFORGE_PROVIDER`, `SKILLFORGE_BASE_URL`, `SKILLFORGE_API_KEY`, `GITHUB_TOKEN`.

## Use

```bash
skillforge from-cli "docker compose"
skillforge from-file ./docker-compose.yml --global
skillforge from-file ./openapi.json --global --agent gemini
skillforge from-url https://github.com/astral-sh/uv --out .cursor/skills
skillforge from-cli git --dry-run     # inspect what would be sent, free
```

## Safety

- `from-cli` executes `<command> --help` and `<command> <sub> --help`. Use trusted tools only.
  Destructive-looking subcommands are not probed.
- Compose environment **values** are never sent to the LLM. Other sources (help text,
  API specs, web pages) are sent as they are: check with `--dry-run`.
- Model-written scripts require `--scripts`. Review them and every generated `SKILL.md`.
- With Ollama, small default context windows can silently cut long sources: raise the
  context size or lower `--max-chars`.

## Develop

```bash
uv sync --extra dev
uv run pytest
```
