"""Jira REST API client."""

from __future__ import annotations

import base64
from typing import Any

import requests

from models.models import JiraIssue
from utils.logger import get_logger

logger = get_logger("jira")

_TIMEOUT_SECONDS = 15


class JiraError(Exception):
    """User-friendly Jira error."""


class JiraClient:
    """Minimal Jira REST API client using email + API token auth."""

    def __init__(self, url: str, email: str, api_token: str) -> None:
        self.base_url = url.rstrip("/")
        self.email = email
        self.api_token = api_token
        auth_bytes = f"{email}:{api_token}".encode("utf-8")
        self._auth_header = {"Authorization": f"Basic {base64.b64encode(auth_bytes).decode('utf-8')}"}
        self._session = requests.Session()
        self._session.headers.update(self._auth_header)
        self._session.headers.update({"Accept": "application/json"})

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = f"{self.base_url}{path}"
        try:
            response = self._session.request(method, url, timeout=_TIMEOUT_SECONDS, **kwargs)
        except requests.exceptions.ConnectTimeout:
            logger.error("Jira connection timed out for %s", self.base_url)
            raise JiraError(
                "Unable to connect to Jira: the connection timed out.\n"
                "Please verify the Jira URL in Settings."
            ) from None
        except requests.exceptions.ConnectionError:
            logger.error("Jira server unreachable at %s", self.base_url)
            raise JiraError(
                "Unable to connect to Jira.\n"
                "Please verify the Jira URL in Settings."
            ) from None
        except requests.exceptions.RequestException as exc:
            logger.error("Jira request failed: %s", type(exc).__name__)
            raise JiraError(
                "Unable to connect to Jira. Please verify the Jira URL and your network connection."
            ) from None
        return response

    def _raise_for_status(self, response: requests.Response) -> None:
        if response.status_code == 200 or response.status_code == 201:
            return
        if response.status_code == 401:
            raise JiraError(
                "Jira authentication failed.\n"
                "Please verify the Jira Email and API Token in Settings."
            )
        if response.status_code == 403:
            raise JiraError(
                "You do not have permission to access this resource in Jira."
            )
        if response.status_code == 404:
            raise JiraError(
                "The Jira resource was not found. Check the issue key and Jira URL."
            )
        if response.status_code == 429:
            raise JiraError(
                "Jira rate limit reached. Please wait a moment and try again."
            )
        logger.error("Jira returned HTTP %s for %s", response.status_code, response.url)
        raise JiraError(
            f"Jira returned an unexpected error (HTTP {response.status_code}).\n"
            "Please try again later."
        )

    def test_connection(self) -> tuple[bool, str]:
        """Verify the Jira credentials and URL work."""
        try:
            response = self._request("GET", "/rest/api/2/myself")
            self._raise_for_status(response)
            display_name = (response.json().get("displayName") or "").strip()
            suffix = f" — logged in as {display_name}" if display_name else ""
            return True, f"Connected to Jira successfully{suffix}."
        except JiraError as exc:
            return False, str(exc)

    def fetch_issue(self, key: str) -> JiraIssue:
        """Fetch and normalize a Jira issue by key."""
        logger.info("Fetching Jira issue %s", key)
        response = self._request(
            "GET",
            f"/rest/api/2/issue/{key}?expand=comments",
        )
        self._raise_for_status(response)
        data = response.json()

        fields = data.get("fields", {})
        comments = [
            comment.get("body", "")
            for comment in fields.get("comment", {}).get("comments", [])
            if comment.get("body")
        ]

        issue_url = f"{self.base_url}/browse/{key}"
        issue = JiraIssue(
            key=key,
            summary=(fields.get("summary") or "").strip(),
            description=(fields.get("description") or "").strip(),
            issue_type=(fields.get("issuetype") or {}).get("name", ""),
            priority=(fields.get("priority") or {}).get("name", ""),
            status=(fields.get("status") or {}).get("name", ""),
            components=[c.get("name", "") for c in fields.get("components", []) if c.get("name")],
            labels=[str(label) for label in fields.get("labels", [])],
            comments=comments,
            url=issue_url,
        )
        logger.info("Fetched issue %s (%s)", key, issue.issue_type)
        return issue
