"""docker-compose and OpenAPI/Swagger loaders."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any

import yaml

from ..models import SkillforgeError, Source, slugify

METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


def load_file(path: Path) -> Source:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise SkillforgeError(f"File not found: {path}")
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    except (ValueError, yaml.YAMLError) as exc:
        raise SkillforgeError(f"Invalid {path.suffix or 'YAML'} file: {exc}") from exc
    if not isinstance(data, dict):
        raise SkillforgeError("Expected a mapping at the top level.")
    if "openapi" in data or "swagger" in data:
        return _openapi(path, data)
    if isinstance(data.get("services"), dict):
        return _compose(path, data)
    raise SkillforgeError("Not a docker-compose or OpenAPI/Swagger file.")


# ---------------------------------------------------------------- compose


def _env_names(env: Any) -> list[str]:
    """Names only: values often hold secrets and must never reach the LLM."""
    if isinstance(env, dict):
        return [str(k) for k in env]
    if isinstance(env, list):
        return [str(item).split("=", 1)[0] for item in env]
    return []


def _compose_script(path: Path) -> str:
    return f"""#!/usr/bin/env bash
# Usage: stack.sh status|logs|restart|health [service...]
set -euo pipefail
FILE="${{COMPOSE_FILE:-}}"
[ -n "$FILE" ] || FILE={shlex.quote(path.as_posix())}
dc() {{ docker compose -f "$FILE" "$@"; }}
action="${{1:-status}}"
[ $# -gt 0 ] && shift
case "$action" in
  status)  dc ps -a "$@" ;;
  logs)    dc logs --tail="${{TAIL:-100}}" --no-color "$@" ;;
  restart) dc restart "$@"; dc ps "$@" ;;
  health)  dc ps -a --format 'table {{{{.Service}}}}\\t{{{{.State}}}}\\t{{{{.Health}}}}' "$@" ;;
  *) echo "usage: $0 status|logs|restart|health [service...]" >&2; exit 2 ;;
esac
"""


def _compose(path: Path, data: dict) -> Source:
    services: dict[str, dict] = {}
    for name, spec in data["services"].items():
        spec = spec or {}
        info: dict[str, Any] = {
            key: spec[key]
            for key in ("image", "container_name", "ports", "depends_on", "volumes",
                        "profiles", "restart", "extends")
            if key in spec
        }
        if "build" in spec:
            info["build"] = True
        if "healthcheck" in spec:
            info["healthcheck"] = True
        if env := _env_names(spec.get("environment")):
            info["env_names"] = env
        services[str(name)] = info

    project = data.get("name") or path.parent.name
    summary = yaml.safe_dump(
        {"project": project, "services": services}, sort_keys=False, allow_unicode=True
    )
    content = (
        f"Compose file: {path.as_posix()}\n"
        "Helper shipped with the skill: scripts/stack.sh status|logs|restart|health [service...]\n"
        "`restart` does NOT apply compose/env changes; `up -d <service>` does.\n\n"
        f"{summary}"
    )
    return Source(
        "compose",
        slugify(f"{project}-ops"),
        str(path),
        content,
        scripts={"scripts/stack.sh": _compose_script(path)},
    )


# ---------------------------------------------------------------- openapi


def _resolve(spec: dict, node: Any) -> dict:
    seen: set[str] = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = str(node["$ref"])
        if ref in seen or not ref.startswith("#/"):
            break
        seen.add(ref)
        target: Any = spec
        for part in ref[2:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            target = target.get(key, {}) if isinstance(target, dict) else {}
        node = target
    return node if isinstance(node, dict) else {}


def _fields(spec: dict, schema: Any) -> str:
    schema = _resolve(spec, schema)
    props: dict = {}
    required: set[str] = set()
    for part in [schema, *(_resolve(spec, s) for s in schema.get("allOf", []))]:
        props.update(part.get("properties", {}))
        required.update(part.get("required", []))
    if not props:
        return schema.get("type", "object")
    out = []
    for name, prop in list(props.items())[:25]:
        kind = _resolve(spec, prop).get("type", "object")
        out.append(f"{name}{'*' if name in required else ''}:{kind}")
    return "{" + ", ".join(out) + "}"


def _operation(spec: dict, method: str, route: str, op: dict, shared: list) -> str:
    params: dict[tuple, dict] = {}
    for raw in [*shared, *op.get("parameters", [])]:
        param = _resolve(spec, raw)
        params[(param.get("name"), param.get("in"))] = param
    line = f"{method.upper()} {route}"
    if summary := (op.get("summary") or op.get("operationId")):
        line += f" # {str(summary).strip()[:100]}"
    body = None
    plain = []
    for (name, where), param in params.items():
        if where == "body":  # Swagger 2
            body = _fields(spec, param.get("schema"))
        else:
            plain.append(f"{where}:{name}{'*' if param.get('required') else ''}")
    request = _resolve(spec, op.get("requestBody"))
    if content := request.get("content"):
        media, value = next(iter(content.items()))
        body = f"{media} {_fields(spec, value.get('schema'))}"
    if plain:
        line += f"\n  params: {', '.join(plain)}"
    if body:
        line += f"\n  body: {body}"
    if codes := [str(c) for c in op.get("responses", {})]:
        line += f"\n  responses: {','.join(codes)}"
    return line


def _openapi(path: Path, spec: dict) -> Source:
    title = str(spec.get("info", {}).get("title") or path.stem)
    servers = [s.get("url", "") for s in spec.get("servers", [])]
    if not servers and spec.get("host"):
        scheme = (spec.get("schemes") or ["https"])[0]
        servers = [f"{scheme}://{spec['host']}{spec.get('basePath', '')}"]
    auth = spec.get("components", {}).get("securitySchemes") or spec.get("securityDefinitions")
    lines = [f"API: {title}", f"Servers: {', '.join(servers) or 'unspecified'}"]
    if auth:
        lines.append("Auth: " + json.dumps(auth, default=str)[:2_000])
    for route, item in (spec.get("paths") or {}).items():
        item = _resolve(spec, item)
        for method in METHODS:
            if isinstance(item.get(method), dict):
                lines.append(_operation(spec, method, route, item[method],
                                        item.get("parameters", [])))
    name = slugify(re.sub(r"\bapi\b", "", title, flags=re.IGNORECASE) + " api")
    return Source("openapi", name, str(path), "\n".join(lines))
