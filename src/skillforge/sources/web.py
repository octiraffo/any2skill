"""Fetch a docs page or GitHub repo README as clean Markdown."""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify

from .. import __version__
from ..models import SkillforgeError, Source, slugify

MAX_BYTES = 3_000_000
NOISE = ("script", "style", "nav", "footer", "aside", "form", "noscript", "svg",
         "iframe", "button", "[role=navigation]", "[aria-hidden=true]")


def html_to_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for selector in NOISE:
        for node in soup.select(selector):
            node.extract()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    for image in root.find_all("img"):
        image.extract()
    text = markdownify(str(root), heading_style="ATX", strip=["a"])
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _get(client: httpx.Client, url: str, headers: dict | None = None) -> tuple[str, str]:
    with client.stream("GET", url, headers=headers) as response:
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if not re.search(r"text|json|yaml|xml|markdown|github", content_type):
            raise SkillforgeError(f"Unsupported content type: {content_type or 'unknown'}")
        data = bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                break
        encoding = response.encoding or "utf-8"
    return bytes(data[:MAX_BYTES]).decode(encoding, errors="replace"), content_type


def load_url(url: str) -> Source:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SkillforgeError("URL must start with http:// or https://")
    parts = [p for p in parsed.path.split("/") if p]
    is_repo = parsed.netloc.lower() in ("github.com", "www.github.com") and len(parts) == 2
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=30,
            headers={"User-Agent": f"skillforge/{__version__}"},
        ) as client:
            if is_repo:
                owner, repo = parts[0], parts[1].removesuffix(".git")
                headers = {"Accept": "application/vnd.github.raw+json"}
                if token := os.getenv("GITHUB_TOKEN"):
                    headers["Authorization"] = f"Bearer {token}"
                content, _ = _get(
                    client, f"https://api.github.com/repos/{owner}/{repo}/readme", headers
                )
                name = slugify(repo)
            else:
                text, content_type = _get(client, url)
                content = html_to_markdown(text) if "html" in content_type else text
                tail = parts[-1].rsplit(".", 1)[0] if parts else ""
                host = parsed.netloc.split(":")[0].removeprefix("www.").removeprefix("docs.")
                name = slugify(f"{host.split('.')[0]} {tail}")
    except httpx.HTTPError as exc:
        raise SkillforgeError(f"Could not fetch {url}: {exc}") from exc

    warnings = []
    if len(content.strip()) < 500:
        warnings.append("Very little text extracted (JavaScript-rendered page?).")
    if not content.strip():
        raise SkillforgeError("No text could be extracted from that URL.")
    return Source("url", name, url, content, warnings=warnings)
