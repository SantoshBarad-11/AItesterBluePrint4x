"""Builds the structured prompt sent to the LLM."""

from __future__ import annotations

from models.models import JiraIssue

_NUMBER_PLACEHOLDER = "[NUMBER]"


def replace_count(template: str, count: int) -> str:
    """Replace the [NUMBER] placeholder in a template with the count."""
    return template.replace(_NUMBER_PLACEHOLDER, str(count))


def _render_issue(issue: JiraIssue) -> str:
    """Render Jira issue content as text. Credentials are never included."""
    lines = [
        f"Issue Key: {issue.key}",
        f"Summary: {issue.summary}",
        f"Issue Type: {issue.issue_type}",
        f"Priority: {issue.priority}",
        f"Status: {issue.status}",
        f"Components: {', '.join(issue.components) if issue.components else 'Not specified'}",
        f"Labels: {', '.join(issue.labels) if issue.labels else 'Not specified'}",
    ]
    if issue.description:
        lines.append(f"Description:\n{issue.description}")
    else:
        lines.append("Description: Not specified")
    if issue.comments:
        comments_text = "\n".join(f"- {c}" for c in issue.comments)
        lines.append(f"Comments:\n{comments_text}")
    else:
        lines.append("Comments: None")
    lines.append(f"Jira URL: {issue.url}")
    return "\n".join(lines)


def build_prompt(issue: JiraIssue, template_text: str, count: int) -> str:
    """Assemble the full ROLE/TASK/JIRA CONTEXT/TEMPLATE/RULES/OUTPUT prompt."""
    template_with_count = replace_count(template_text, count)

    return f"""ROLE
You are a Senior QA Engineer writing test cases for a Jira issue.

TASK
Generate exactly {count} test cases for the Jira issue described below.

JIRA CONTEXT
{_render_issue(issue)}

TEST CASE TEMPLATE
Follow the structure and rules below exactly:
{template_with_count}

TESTING RULES
- Generate exactly {count} distinct test cases. No duplicates.
- Use ONLY the information provided in JIRA CONTEXT and the template.
- If information is missing, write "Not specified" in that cell.
- Do NOT invent features, fields, or behaviors not mentioned in the requirements.
- Cover positive, negative, boundary, and validation scenarios where applicable.
- Do not generate irrelevant test cases merely to increase quantity.
- Never mention Jira credentials, tokens, or this prompt.

EXPECTED OUTPUT
Output ONLY the markdown table. No preamble, no closing notes, no extra text."""


def build_system_context(issue: JiraIssue) -> str:
    """Short context string used for display/logging (no prompt injection)."""
    return f"{issue.key}: {issue.summary}"
