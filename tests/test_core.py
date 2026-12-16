import json

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from skillforge.cli import app
from skillforge.generator import generate, parse_response, write_skill
from skillforge.llm import LLMClient, LLMConfig
from skillforge.models import SkillforgeError, Source
from skillforge.sources.command import parse_subcommands
from skillforge.sources.files import load_file
from skillforge.sources.web import html_to_markdown

GOOD = "---\nname: x\ndescription: Does X. Use when: asked.\n---\n## Commands\n`x run`\n"


class FakeLLM:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def complete(self, system, user):
        self.calls += 1
        return self.answers.pop(0)


def test_subcommands_skip_risky():
    text = "Usage: t\n\nCommands:\n  build   Build it\n  rm      Remove\n  logs    Logs\n"
    assert parse_subcommands(text) == ["build", "logs"]


def test_compose_never_leaks_secrets(tmp_path):
    path = tmp_path / "docker-compose.yml"
    path.write_text("name: shop\nservices:\n  db:\n    image: postgres:16\n"
                    "    environment:\n      POSTGRES_PASSWORD: hunter2\n")
    source = load_file(path)
    assert "hunter2" not in source.content
    assert "POSTGRES_PASSWORD" in source.content
    assert source.name == "shop-ops"
    assert "{{.Service}}" in source.scripts["scripts/stack.sh"]


def test_openapi_resolves_refs(tmp_path):
    spec = {
        "openapi": "3.0.0", "info": {"title": "Pet API"},
        "paths": {"/pets": {"post": {"requestBody": {"content": {"application/json": {
            "schema": {"$ref": "#/components/schemas/Pet"}}}}}}},
        "components": {"schemas": {"Pet": {
            "required": ["name"], "properties": {"name": {"type": "string"}}}}},
    }
    path = tmp_path / "openapi.json"
    path.write_text(json.dumps(spec))
    source = load_file(path)
    assert "name*:string" in source.content
    assert source.name == "pet-api"


def test_html_noise_removed():
    html = "<body><nav>menu</nav><main><h1>Title</h1><script>bad()</script></main></body>"
    assert html_to_markdown(html) == "# Title"


def test_frontmatter_repaired_and_name_forced():
    markdown, _ = parse_response(f"```markdown\n{GOOD}```", "my-skill")
    meta = yaml.safe_load(markdown.split("---")[1])
    assert meta == {"name": "my-skill", "description": "Does X. Use when: asked."}


def test_retry_then_write(tmp_path):
    llm = FakeLLM("nonsense", GOOD + "===FILE: scripts/a.py===\nprint(1)\n===END===\n")
    skill = generate(Source("cli", "x", "x", "help"), llm)
    assert llm.calls == 2
    assert skill.scripts == {}
    folder = write_skill(skill, tmp_path)
    assert (folder / "SKILL.md").exists()
    with pytest.raises(SkillforgeError):
        write_skill(skill, tmp_path)


def test_script_paths_cannot_escape():
    raw = GOOD + "===FILE: scripts/../../evil.sh===\nrm -rf /\n===END===\n"
    assert parse_response(raw, "x")[1] == {}


@pytest.mark.parametrize(
    "provider,payload",
    [
        ("anthropic", {"content": [{"type": "text", "text": "ok"}]}),
        ("openai", {"choices": [{"message": {"content": "ok"}}]}),
    ],
)
def test_llm_providers(provider, payload):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    client = LLMClient(LLMConfig(provider, "m", "http://llm", "k"), transport)
    assert client.complete("s", "u") == "ok"


def test_cli_dry_run(tmp_path):
    path = tmp_path / "compose.yaml"
    path.write_text("services:\n  web:\n    image: nginx\n")
    result = CliRunner().invoke(app, ["from-file", str(path), "--dry-run"])
    assert result.exit_code == 0
    assert "nginx" in result.stdout


def test_subcommands_rich_and_git_layouts():
    rich = "╭─ Commands ─────╮\n│ from-cli   Build │\n│ version    Print │\n╰────────────────╯\n"
    git = "These are common Git commands:\n\nstart a working area\n   clone     Clone\n"
    assert parse_subcommands(rich) == ["from-cli", "version"]
    assert parse_subcommands(git) == ["clone"]
