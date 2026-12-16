"""skillforge command line interface."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from . import __version__
from .generator import estimate_tokens, generate, skill_root, write_skill
from .llm import LLMClient, LLMConfig
from .models import SkillforgeError, Source, slugify
from .sources import load_command, load_file, load_url

app = typer.Typer(
    help="Forge token-lean Agent Skills from CLIs, files and docs.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()
errors = Console(stderr=True)


class Agent(str, Enum):
    claude = "claude"
    gemini = "gemini"


NameOpt = Annotated[str | None, typer.Option("--name", "-n", help="Skill name.")]
GlobalOpt = Annotated[bool, typer.Option("--global", "-g", help="Save in ~/.<agent>/skills.")]
AgentOpt = Annotated[Agent, typer.Option("--agent", "-a", help="Target for --global.")]
OutOpt = Annotated[Path | None, typer.Option("--out", "-o", help="Custom skills directory.")]
ForceOpt = Annotated[bool, typer.Option("--force", "-f", help="Overwrite an existing skill.")]
ProviderOpt = Annotated[
    str | None, typer.Option("--provider", help="anthropic|openai|openrouter|ollama")
]
ModelOpt = Annotated[str | None, typer.Option("--model", "-m", help="LLM model id.")]
BudgetOpt = Annotated[int, typer.Option("--budget", min=200, help="Target SKILL.md tokens.")]
CharsOpt = Annotated[int, typer.Option("--max-chars", min=1000, help="Source size limit.")]
ScriptsOpt = Annotated[bool, typer.Option("--scripts", help="Let the model write helpers.")]
DryOpt = Annotated[bool, typer.Option("--dry-run", help="Show extracted source; no LLM call.")]


@dataclass
class Options:
    name: str | None
    use_global: bool
    agent: Agent
    out: Path | None
    force: bool
    provider: str | None
    model: str | None
    budget: int
    max_chars: int
    scripts: bool
    dry_run: bool


def _run(load: Callable[[], Source], opt: Options) -> None:
    try:
        with console.status("Reading source..."):
            source = load()
        console.print(
            f"[green]✓[/] {source.kind}: ~{estimate_tokens(source.content):,} source tokens"
        )
        if opt.dry_run:
            console.print(source.content[: opt.max_chars], markup=False, highlight=False)
            return

        root = skill_root(opt.use_global, opt.agent.value, opt.out)
        target = root.expanduser() / slugify(opt.name or source.name) / "SKILL.md"
        # Fail before paying for an LLM call.
        if target.exists() and not opt.force:
            raise SkillforgeError(f"{target} already exists. Use --force to overwrite.")

        config = LLMConfig.from_env(opt.provider, opt.model)
        with console.status(f"Forging with {config.provider}/{config.model}..."):
            skill = generate(
                source, LLMClient(config), opt.name, opt.budget, opt.max_chars, opt.scripts
            )
        folder = write_skill(skill, root, opt.force)
    except (SkillforgeError, ValueError) as exc:
        errors.print(f"[red]Error:[/] {escape(str(exc))}")
        raise typer.Exit(1) from exc

    for warning in skill.warnings:
        console.print(f"[yellow]![/] {escape(warning)}")
    files = ["SKILL.md", *skill.scripts]
    console.print(
        Panel(
            escape(f"{folder}\n" + "\n".join(f"  {f}" for f in files))
            + f"\n~{skill.tokens:,} tokens",
            title=f"Skill '{skill.name}' ready",
            border_style="green",
        )
    )


@app.command("from-cli")
def from_cli(
    command: Annotated[str, typer.Argument(help='e.g. "docker compose"')],
    name: NameOpt = None,
    use_global: GlobalOpt = False,
    agent: AgentOpt = Agent.claude,
    out: OutOpt = None,
    force: ForceOpt = False,
    provider: ProviderOpt = None,
    model: ModelOpt = None,
    budget: BudgetOpt = 1500,
    max_chars: CharsOpt = 60_000,
    scripts: ScriptsOpt = False,
    dry_run: DryOpt = False,
    max_subcommands: Annotated[int, typer.Option(min=0, help="Subcommands to probe.")] = 12,
) -> None:
    """Build a skill from a tool's --help (this EXECUTES the command)."""
    opt = Options(name, use_global, agent, out, force, provider, model,
                  budget, max_chars, scripts, dry_run)
    _run(lambda: load_command(command, max_subcommands), opt)


@app.command("from-file")
def from_file(
    path: Annotated[Path, typer.Argument(help="docker-compose.yml or OpenAPI/Swagger spec.")],
    name: NameOpt = None,
    use_global: GlobalOpt = False,
    agent: AgentOpt = Agent.claude,
    out: OutOpt = None,
    force: ForceOpt = False,
    provider: ProviderOpt = None,
    model: ModelOpt = None,
    budget: BudgetOpt = 1500,
    max_chars: CharsOpt = 60_000,
    scripts: ScriptsOpt = False,
    dry_run: DryOpt = False,
) -> None:
    """Build a skill from a compose file or an API spec."""
    opt = Options(name, use_global, agent, out, force, provider, model,
                  budget, max_chars, scripts, dry_run)
    _run(lambda: load_file(path), opt)


@app.command("from-url")
def from_url(
    url: Annotated[str, typer.Argument(help="Docs page or GitHub repository.")],
    name: NameOpt = None,
    use_global: GlobalOpt = False,
    agent: AgentOpt = Agent.claude,
    out: OutOpt = None,
    force: ForceOpt = False,
    provider: ProviderOpt = None,
    model: ModelOpt = None,
    budget: BudgetOpt = 1500,
    max_chars: CharsOpt = 60_000,
    scripts: ScriptsOpt = False,
    dry_run: DryOpt = False,
) -> None:
    """Build a skill from documentation on the web."""
    opt = Options(name, use_global, agent, out, force, provider, model,
                  budget, max_chars, scripts, dry_run)
    _run(lambda: load_url(url), opt)


@app.command()
def version() -> None:
    """Print the version."""
    console.print(__version__)


if __name__ == "__main__":
    app()
