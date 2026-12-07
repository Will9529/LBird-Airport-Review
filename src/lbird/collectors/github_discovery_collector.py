from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx

from lbird.collectors.catalog_collector import parse_markdown_table
from lbird.http_client import PoliteHttpClient


NON_DIRECTORY_REPO_HINTS = (
    "subconverter",
    "free-nodes",
    "freenode",
    "free-node",
    "crawler",
    "scraper",
    "v2board",
    "xboard",
    "sspanel",
    "sing-box",
    "mihomo",
    "clash-verge",
    "v2rayn",
    "openclash",
    "passwall",
)
AIRPORT_DIR_POSITIVE_HINTS = (
    "机场推荐",
    "机场评测",
    "机场测评",
    "机场榜单",
    "机场排行",
    "jichang",
    "airport-recommend",
    "airport-review",
    "airport-list",
)


def is_likely_airport_directory_repo(full_name: str, description: str = "") -> bool:
    blob = f"{full_name} {description}".lower()
    if "lbird-airport-review" in blob:
        return False
    has_positive = any(h in blob for h in AIRPORT_DIR_POSITIVE_HINTS)
    has_negative = any(h in blob for h in NON_DIRECTORY_REPO_HINTS)
    if has_negative and not has_positive:
        return False
    return has_positive


async def discover_github_directories(
    discovery_cfg: dict[str, Any],
    http_client: PoliteHttpClient,
    known_repos: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Search public GitHub repositories for newly updated airport directory READMEs."""
    if not discovery_cfg or not discovery_cfg.get("enabled"):
        return []

    queries = discovery_cfg.get("queries") or []
    max_repos = max(1, min(5, int(discovery_cfg.get("max_repos_per_query") or 3)))
    known = {r.lower() for r in (known_repos or set())}

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": http_client.user_agent,
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    discovered: list[dict[str, Any]] = []
    seen_repos: set[str] = set()

    async with httpx.AsyncClient(timeout=10.0, headers=headers) as api_client:
        for q in queries[:4]:
            url = f"https://api.github.com/search/repositories?q={quote(str(q))}&sort=updated&order=desc&per_page={max_repos}"
            try:
                resp = await api_client.get(url)
                if resp.status_code != 200:
                    continue
                items = resp.json().get("items") or []
            except Exception:
                continue

            for repo in items[:max_repos]:
                full_name = str(repo.get("full_name") or "").strip()
                desc = str(repo.get("description") or "").strip()
                branch = str(repo.get("default_branch") or "main").strip()
                if not full_name or full_name.lower() in known or full_name.lower() in seen_repos:
                    continue
                if not is_likely_airport_directory_repo(full_name, desc):
                    continue
                seen_repos.add(full_name.lower())

                raw_url = f"https://raw.githubusercontent.com/{full_name}/{branch}/README.md"
                md_resp = await http_client.get(raw_url, check_robots=False)
                if md_resp.ok and md_resp.text:
                    for item in parse_markdown_table(md_resp.text, strict=True):
                        item["tags"] = list(dict.fromkeys(["自动发现", "公开索引"] + (item.get("tags") or [])))
                        discovered.append(item)

    return discovered
