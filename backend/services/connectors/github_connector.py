"""
GitHub Connector — pulls recent commits and diffs from GitHub REST API.
Used to auto-enrich incidents with deployment context.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
import structlog

from config import settings

logger = structlog.get_logger()

_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
_GITHUB_API = "https://api.github.com"


class GitHubConnector:
    """
    Pulls recent commits from configured GitHub repos within an incident time window.
    Uses personal access token or OAuth token from settings.
    """

    @property
    def is_configured(self) -> bool:
        return bool(settings.github_token and settings.github_repos)

    async def fetch_recent_commits(
        self,
        incident_time: datetime,
        lookback_minutes: Optional[int] = None,
        max_per_repo: int = 20,
    ) -> list[dict]:
        """
        Fetch commits across all configured repos in the incident window.
        Returns list of dicts ready for ingestion via the commits endpoint.
        """
        if not self.is_configured:
            logger.info("github_connector_not_configured")
            return []

        window = lookback_minutes or settings.connector_lookback_minutes
        since = incident_time - timedelta(minutes=window)
        until = incident_time + timedelta(minutes=10)

        repos = [r.strip() for r in settings.github_repos.split(",") if r.strip()]
        all_commits: list[dict] = []

        for repo in repos:
            commits = await self._fetch_repo_commits(repo, since, until, max_per_repo)
            all_commits.extend(commits)

        logger.info("github_commits_fetched", total=len(all_commits), repos=len(repos))
        return all_commits

    async def _fetch_repo_commits(
        self,
        repo: str,
        since: datetime,
        until: datetime,
        max_results: int,
    ) -> list[dict]:
        """Fetch commits from a single repo via GitHub REST API."""
        headers = {
            "Authorization": f"token {settings.github_token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        params = {
            "since": since.isoformat(),
            "until": until.isoformat(),
            "per_page": str(min(max_results, 100)),
        }

        url = f"{_GITHUB_API}/repos/{repo}/commits"

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                commits_data = resp.json()[:max_results]

                sem = asyncio.Semaphore(5)

                async def _files_for(sha: str) -> tuple[list[str], str]:
                    async with sem:
                        return await self._fetch_commit_files(client, repo, sha, headers)

                files_per_commit = await asyncio.gather(
                    *[_files_for(c.get("sha", "")) for c in commits_data]
                )

            results: list[dict] = []
            for c, (files_changed, patch_summary) in zip(commits_data, files_per_commit):
                sha = c.get("sha", "")
                commit_info = c.get("commit", {})
                author = commit_info.get("author", {})

                results.append({
                    "sha": sha,
                    "author": author.get("email", "unknown"),
                    "message": commit_info.get("message", ""),
                    "timestamp": author.get("date", since.isoformat()),
                    "files_changed": files_changed,
                    "diff_summary": patch_summary or f"Commit from {repo}",
                })

            logger.info(
                "github_repo_commits_fetched",
                repo=repo,
                count=len(results),
            )
            return results

        except httpx.HTTPStatusError as e:
            logger.error(
                "github_api_error",
                repo=repo,
                status=e.response.status_code,
                detail=e.response.text[:200],
            )
            return []
        except Exception as e:
            logger.error("github_fetch_failed", repo=repo, error=str(e))
            return []

    async def _fetch_commit_files(
        self, client: httpx.AsyncClient, repo: str, sha: str, headers: dict
    ) -> tuple[list[str], str]:
        """Fetch changed filenames and a bounded patch summary for risk scoring."""
        if not sha:
            return [], ""
        url = f"{_GITHUB_API}/repos/{repo}/commits/{sha}"
        try:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            files = data.get("files", [])
            names = [f.get("filename", "") for f in files]
            snippets = []
            for f in files[:5]:
                patch = f.get("patch")
                if patch:
                    snippets.append(f"{f.get('filename', '')}:\n{patch[:300]}")
            summary = "\n".join(snippets)[:1200] if snippets else f"Commit from {repo}"
            return names, summary
        except Exception:
            return [], f"Commit from {repo}"
