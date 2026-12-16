# any2skill

**Turn any CLI, docker-compose file, API spec or docs page into an Agent Skill.**

Your AI agent guesses commands and flags. A short `SKILL.md` gives it the right ones,
without loading pages of documentation into its context.

> Early version (v0.1). The command is `skillforge`. Feedback and issues are welcome.

## Install

```bash
uv tool install https://github.com/octiraffo/any2skill/archive/refs/heads/main.zip
```

## Quick start

```bash
export ANTHROPIC_API_KEY="your-key"     # PowerShell: $env:ANTHROPIC_API_KEY="your-key"
skillforge from-cli uv
```

The result is saved in `./skills/uv/SKILL.md`.

No API key yet? Preview what would be sent, for free:

```bash
skillforge from-cli uv --dry-run
```

## Sources

| Command | Input |
|---|---|
| `skillforge from-cli "git"` | `--help` of a tool and its subcommands |
| `skillforge from-file docker-compose.yml` | Compose services, plus a helper script |
| `skillforge from-file openapi.json` | OpenAPI / Swagger spec |
| `skillforge from-url https://...` | Docs page or GitHub README |

Add `--global` to save in `~/.claude/skills/` (or `--global --agent gemini`).

## Providers

| Provider | Required variables |
|---|---|
| Anthropic | `ANTHROPIC_API_KEY` |
| OpenAI | `OPENAI_API_KEY`, `SKILLFORGE_MODEL` |
| OpenRouter | `OPENROUTER_API_KEY`, `SKILLFORGE_MODEL` |
| Ollama | `SKILLFORGE_PROVIDER=ollama`, `SKILLFORGE_MODEL` |

## Safety

- `from-cli` runs the command with `--help`. Use it only with tools you trust.
- Environment variable values in compose files are never sent to the AI.
  Other sources are sent as they are: check them with `--dry-run`.
- Scripts written by the AI are saved only with `--scripts`. Review them.

## License

MIT
