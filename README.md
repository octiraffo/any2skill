# any2skill
# skillforge

**Turn any CLI tool, OpenAPI spec, or `docker-compose.yml` into a token-optimized `SKILL.md` for AI coding agents in seconds.**

Stop wasting context window tokens pasting massive `--help` outputs or writing boilerplate Agent Skills by hand. `skillforge` inspects your local tools, services, or docs and compiles a battle-tested, ultra-compact skill folder ready for **Claude Code**, **Gemini CLI**, **Cursor**, and **Windsurf**.

---

## ✨ Features

- **CLI to Skill:** Runs `--help` across subcommands and distills only the flags and workflows your agent actually needs.
- **Docker Compose to Skill:** Reads your `docker-compose.yml` and teaches your agent how to manage, debug, and query your local stack safely.
- **Docs/OpenAPI to Skill:** Scrapes documentation URLs or Swagger specs and strips out all the fluff.
- **Token-Diet Engine:** Strictly enforces concise markdown and high-signal examples to keep your agent's context window fast and cheap.
- **Zero Lock-in:** Works with Anthropic, OpenAI, OpenRouter, or local models via Ollama.

---

## 🚀 Quickstart

Run instantly without permanent installation using `uv`:

```bash
# Generate a skill from any CLI tool installed on your machine
uvx skillforge from-cli "ffmpeg"

# Generate a skill from your local infrastructure
uvx skillforge from-file ./docker-compose.yml --name local-stack

# Generate a skill from online documentation
uvx skillforge from-url https://example.com --name example-api
```

### Install globally

```bash
uv tool install skillforge
# or
pipx install skillforge
```

---

## ⚙️ Configuration

Set your preferred LLM provider via environment variables:

```bash
export SKILLFORGE_API_KEY="your-api-key"
export SKILLFORGE_MODEL="claude-3-5-haiku-latest" # or gpt-4o-mini, ollama/llama3, etc.
```

---

## 📂 Output Structure

By default, `skillforge` outputs a clean, standard-compliant skill directory:

```text
.claude/skills/ffmpeg/
└── SKILL.md   # Frontmatter triggers + high-density commands + edge cases
```

Use `--target cursor` or `--target gemini` to automatically place the generated skill in the right directory for your workflow.

---

## 🗺️ Roadmap

- [x] CLI `--help` recursive parser
- [x] `docker-compose.yml` & OpenAPI parser
- [ ] Auto-validation sandbox (tests generated commands in a dry-run before saving)
- [ ] Interactive TUI mode to select which subcommands to include

---

## 🤝 Contributing

PRs are welcome! If you have ideas for new extractors (e.g., `Makefile`, `package.json`, `kubectl`), open an issue or submit a pull request.

## 📄 License

MIT
