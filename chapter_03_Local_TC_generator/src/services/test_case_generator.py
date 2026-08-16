"""End-to-end test case generation service."""

from __future__ import annotations

from pathlib import Path

from config.config_manager import validate_config
from jira.jira_client import JiraClient, JiraError
from llm.base import LLMError
from llm.llm_manager import LLMManager
from models.models import AppConfig, GenerationResult
from prompts.prompt_builder import build_prompt
from utils.logger import get_logger
from utils.validators import extract_jira_key, validate_issue_key_or_raise

logger = get_logger("service")

_TEMPLATE_FILE_NAME = "testcase_creator.md"


class GenerationServiceError(Exception):
    """User-friendly error raised by the generator service."""


class TestCaseGenerator:
    """Orchestrates Jira fetch -> template load -> prompt build -> LLM call."""

    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self.jira = JiraClient(cfg.jira_url, cfg.jira_email, cfg.jira_api_token)
        self.llm = LLMManager(cfg)

    @staticmethod
    def _resolve_template_path(template_folder: str) -> Path:
        folder = Path(template_folder)
        if not folder.is_absolute():
            folder = Path(__file__).resolve().parent.parent / folder
        return folder / _TEMPLATE_FILE_NAME

    def load_template(self) -> str:
        """Read the test-case template from the configured template folder."""
        template_path = self._resolve_template_path(self.cfg.template_folder)
        try:
            content = template_path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            logger.error("Template not readable at %s", template_path)
            raise GenerationServiceError(
                f"Test case template not found at {template_path}.\n"
                "Please verify the Template Folder setting in Settings."
            ) from None
        if not content:
            raise GenerationServiceError("The test case template is empty.")
        return content

    def generate(self, user_request: str, count: int, preferred: str | None = None) -> GenerationResult:
        """Full pipeline: parse request -> Jira -> template -> LLM -> result."""
        problems = validate_config(self.cfg)
        if problems:
            raise GenerationServiceError(
                "Configuration is incomplete:\n- " + "\n- ".join(problems)
                + "\n\nPlease complete the Settings page."
            )

        key = extract_jira_key(user_request)
        try:
            key = validate_issue_key_or_raise(key or "")
        except ValueError as exc:
            raise GenerationServiceError(str(exc)) from None

        try:
            issue = self.jira.fetch_issue(key)
        except JiraError as exc:
            raise GenerationServiceError(str(exc)) from None

        template = self.load_template()
        prompt = build_prompt(issue, template, count)

        try:
            return self.llm.generate(prompt, key, preferred=preferred)
        except LLMError as exc:
            raise GenerationServiceError(str(exc)) from None
