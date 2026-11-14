"""Parsers, tested against the real export formats.

These are the rules that decide whether a question can be answered at all: a test
case must stay one row, a JIRA ticket must keep its key, a transcript must not split
a speaker, and a CI log must yield failure blocks instead of ten thousand noise
lines. Every sample below is trimmed from the real files in ``Data/``.
"""

from __future__ import annotations

from pathlib import Path

from app.config import SETTINGS
from app.parsers import parse_file

# --------------------------------------------------------------------- helpers
def write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def parse(path: Path, parser: str, doc_id: str | None = None, repo: str = ""):
    return parse_file(
        parser=parser,
        path=path,
        source_type="test_source",
        source_name="99_Test",
        doc_id=doc_id or path.name,
        settings=SETTINGS,
        repo=repo,
    )


# ------------------------------------------------------------------ test cases
TEST_CASES_CSV = """Test Case ID,Module,Title,Priority,Steps,Expected Result,Automation,JIRA
TC-LOGIN-003,Login,Account locks after five failed attempts,P2,"1. Fail five times","Account locked for 30 minutes",No,
TC-LOGIN-005,Login,Login from a non allowlisted IP is rejected,P1,"1. Log in from CI","Error banner shown",Yes,QAB-101
TC-CHK-001,Checkout,Checkout with two products in parallel,P1,"1. Two sessions","Each cart is correct",No,QAB-103
"""


def test_one_row_becomes_exactly_one_chunk(tmp_path):
    path = write(tmp_path, "testdata.csv", TEST_CASES_CSV)
    chunks = [c for c in parse(path, "testcases") if c.metadata["part"] == "test_case"]
    assert len(chunks) == 3
    # The whole point of row-atomic chunking: no chunk may contain another row.
    for chunk in chunks:
        others = [c for c in chunks if c is not chunk]
        assert not any(other.metadata["test_case_id"] in chunk.text for other in others)


def test_test_case_headers_are_aliased_and_metadata_populated(tmp_path):
    path = write(tmp_path, "testdata.csv", TEST_CASES_CSV)
    chunks = parse(path, "testcases")
    first = next(c for c in chunks if c.metadata.get("test_case_id") == "TC-LOGIN-005")
    assert first.metadata["module"] == "Login"
    assert first.metadata["priority"] == "P1"
    assert first.metadata["jira_key"] == "QAB-101"
    assert "Test Case TC-LOGIN-005" in first.text
    assert "Error banner shown" in first.text


def test_module_rollup_is_added_for_multi_case_modules(tmp_path):
    path = write(tmp_path, "testdata.csv", TEST_CASES_CSV)
    chunks = parse(path, "testcases")
    rollups = [c for c in chunks if c.metadata["part"] == "module_rollup"]
    assert [r.metadata["module"] for r in rollups] == ["Login"]
    assert "2 test cases" in rollups[0].text


def test_rollup_shares_the_file_doc_id_so_it_is_deleted_with_it(tmp_path):
    path = write(tmp_path, "testdata.csv", TEST_CASES_CSV)
    chunks = parse(path, "testcases", doc_id="08_Test_Cases/testdata.csv")
    assert {c.metadata["doc_id"] for c in chunks} == {"08_Test_Cases/testdata.csv"}


# ----------------------------------------------------------------------- JIRA
JIRA_MD = """[QAB-102] Flaky: testLoginPositiveVWO passes only on retry Created: 08/Apr/26  Updated: 10/Apr/26
Status:\tIn Progress
Project:\tQABuddy Sample
Components:\tSelenium Framework

Type:\tBug\tPriority:\tMedium
Reporter:\tAnanya Rao\tAssignee:\tPramod
Labels:\tflaky, selenium, wait

 Description \t 
In build #143 testLoginPositiveVWO failed its first attempt with TimeoutException.

Proposed fix: replace waitJVM(5000) with an explicit wait.

Comments
Comment by Pramod [ 09/Apr/26 ]
Agreed. The test is quarantined until the wait is fixed.

Generated at Sat Apr 11 10:02:40 UTC 2026 by Ananya Rao using Jira 1001.0.0-SNAPSHOT.
"""


def test_jira_ticket_keeps_its_identity_and_body(tmp_path):
    path = write(tmp_path, "QAB-102.md", JIRA_MD)
    chunks = parse(path, "tickets")
    assert len(chunks) == 2
    ticket = next(c for c in chunks if c.metadata["part"] == "ticket")
    assert ticket.metadata["ticket_key"] == "QAB-102"
    assert ticket.metadata["status"] == "In Progress"
    assert ticket.metadata["priority"] == "Medium"
    assert "flaky" in str(ticket.metadata["labels"])
    assert "waitJVM(5000)" in ticket.text
    # Field lines must not leak into the description.
    assert "Reporter: Ananya Rao" in ticket.text
    assert "Description:" in ticket.text


def test_jira_comments_are_a_separate_chunk(tmp_path):
    path = write(tmp_path, "QAB-102.md", JIRA_MD)
    chunks = parse(path, "tickets")
    comments = next(c for c in chunks if c.metadata["part"] == "comments")
    assert "quarantined until the wait is fixed" in comments.text
    assert comments.metadata["comment_count"] == 1
    assert "Generated at" not in comments.text


def test_a_non_jira_markdown_file_falls_back_to_prose(tmp_path):
    path = write(tmp_path, "notes.md", "# Notes\n\nSome prose about the release.")
    chunks = parse(path, "tickets")
    assert chunks and "Some prose" in chunks[0].text


# ------------------------------------------------------------------ transcripts
VTT = """WEBVTT

1
00:00:01.000 --> 00:00:09.500
<v Ananya Rao>Selenium regression has been green since 143 but the positive login test needed one retry.

2
00:00:09.600 --> 00:00:17.200
<v Rahul Verma>The login health check stage logs in once before the suite and fails the build fast.
"""


def test_transcript_keeps_speakers_and_timestamps(tmp_path):
    path = write(tmp_path, "standup.vtt", VTT)
    chunks = parse(path, "transcript")
    assert len(chunks) >= 1
    assert "Ananya Rao: Selenium regression" in chunks[0].text
    assert "Rahul Verma:" in chunks[0].text
    assert chunks[0].metadata["start_time"] == "00:00:01.000"
    assert chunks[0].metadata["end_time"] == "00:00:17.200"
    assert set(chunks[0].metadata["speakers"]) == {"Ananya Rao", "Rahul Verma"}


# --------------------------------------------------------------------- diagram
LUCID_CSV = """Id,Name,Shape Library,Page ID,Contained By,Group,Line Source,Line Destination,Source Arrow,Destination Arrow,Status,Text Area 1,Text Area 2,Comments
1,Page,,,,,,,,,,Login Authentication Flow,,
2,Terminator,Flowchart Shapes,1,,,,,,,,User opens app.vwo.com/#/login,,
3,Process,Flowchart Shapes,1,,,,,,,,Enter email and password,,
4,Decision,Flowchart Shapes,1,,,,,,,,IP / location risk check passed?,,
5,Process,Flowchart Shapes,1,,,,,,,,Show error banner,,
20,Line,,1,,,2,3,None,Arrow,,,,,
21,Line,,1,,,3,4,None,Arrow,,,,,
22,Line,,1,,,4,5,None,Arrow,,No (blocked),,,
"""


def test_lucid_csv_is_rebuilt_as_a_graph_not_a_table(tmp_path):
    path = write(tmp_path, "Login_Authentication_Flow.csv", LUCID_CSV)
    chunks = parse(path, "diagram")
    assert len(chunks) == 1
    text = chunks[0].text
    assert "Flowchart: Login Authentication Flow" in text
    assert '- [2] terminator "User opens app.vwo.com/#/login"' in text
    assert "Connections:" in text
    assert "User opens app.vwo.com/#/login\" -> process \"Enter email and password\"" in text
    # The raw spreadsheet row must not survive into the embedded text.
    assert "20,Line,,1,,,2,3" not in text
    assert chunks[0].metadata["node_count"] == 4
    assert chunks[0].metadata["edge_count"] == 3


# ------------------------------------------------------------------------ code
JAVA = """package com.thetestingacademy.pages;

import org.openqa.selenium.By;

public class LoginPage {
    private final By username = By.id("login-username");

    public void loginToVWOLoginValidCreds(String user, String pass) {
        if (user == null) {
            throw new IllegalArgumentException("user");
        }
        driver.findElement(By.id("login-password")).sendKeys(pass);
    }

    public String headerText() {
        return driver.findElement(By.xpath("//h6")).getText();
    }
}
"""


def test_code_chunks_carry_class_and_method_and_a_breadcrumb(tmp_path):
    path = write(tmp_path, "LoginPage.java", JAVA)
    chunks = parse(path, "code", doc_id="07_Source_Codes/selenium/src/LoginPage.java", repo="selenium")
    symbols = {c.metadata["symbol"] for c in chunks}
    assert {"imports", "LoginPage", "LoginPage.loginToVWOLoginValidCreds", "LoginPage.headerText"} <= symbols
    method = next(c for c in chunks if c.metadata["symbol"] == "LoginPage.loginToVWOLoginValidCreds")
    # The breadcrumb is what makes the chunk findable; the repo must appear once.
    assert method.text.startswith("selenium / src/LoginPage.java :: LoginPage.loginToVWOLoginValidCreds")
    assert method.metadata["language"] == "java"
    assert method.metadata["file_path"] == "src/LoginPage.java"
    assert "login-password" in method.text


def test_nested_blocks_are_not_emitted_as_separate_chunks(tmp_path):
    path = write(tmp_path, "LoginPage.java", JAVA)
    symbols = [c.metadata["symbol"] for c in parse(path, "code", repo="selenium")]
    assert "if" not in symbols and "IllegalArgumentException" not in symbols


def test_python_uses_the_real_parser(tmp_path):
    source = '''"""Module docstring."""

import os


class Retriever:
    def search(self, query):
        return query

    def other(self):
        return None


def module_level():
    return os.getcwd()
'''
    path = write(tmp_path, "retriever.py", source)
    chunks = parse(path, "code", doc_id="07_Source_Codes/x/retriever.py", repo="x")
    symbols = {c.metadata["symbol"] for c in chunks}
    assert {"module", "Retriever", "Retriever.search", "Retriever.other", "module_level"} <= symbols


# ---------------------------------------------------------------------- prose
def test_markdown_sections_become_metadata(tmp_path):
    path = write(
        tmp_path,
        "handbook.md",
        "# QA Process Handbook\n\n## 4. Flaky test policy\n\nTwo flaky builds in 7 days quarantine the test.\n",
    )
    chunks = parse(path, "prose")
    assert any(c.metadata.get("section") == "QA Process Handbook > 4. Flaky test policy" for c in chunks)


def test_pdf_word_per_line_layout_is_reflowed():
    """Regression: if this breaks, PRD chunks read like shattered words again."""
    from app.parsers.prose import _reflow

    shattered = "Product\n\nRequirements\n\nDocument\n\n(PRD)\n\nProduct\n\nName:"
    assert "\n\nRequirements" not in _reflow(shattered)
    assert "Product Requirements Document" in _reflow(shattered).replace("\n", " ")


def test_normal_prose_is_left_alone_by_the_reflow_guard():
    from app.parsers.prose import _reflow

    normal = "\n".join(f"Line {index} has several words here to keep" for index in range(10))
    assert _reflow(normal) == normal


# ----------------------------------------------------------------------- logs
MAVEN_LOG = """Started by timer
[2026-04-05T02:11:52.771Z] PASSED: com.thetestingacademy.tests.TestVWOLogin_03.test_negative_vwo_login
[2026-04-05T02:12:18.450Z] FAILED: com.thetestingacademy.tests.TestVWOLogin_03.testLoginPositiveVWO
[2026-04-05T02:12:18.450Z] org.openqa.selenium.TimeoutException: Expected condition failed: waiting for visibility of element located by By.xpath: //h6
[2026-04-05T02:12:18.451Z] \tat com.thetestingacademy.utils.WaitHelpers.visibilityOfElement(WaitHelpers.java:76)
[2026-04-05T02:12:45.300Z] Tests run: 4, Failures: 2, Skips: 0
[2026-04-05T02:12:45.513Z] [ERROR]   TestVWOLogin_03.testLoginPositiveVWO:62 » Timeout Expected condition failed: waiting for visibility of element located by By.xpath: //h6
Finished: FAILURE
"""


def test_maven_log_yields_a_summary_and_one_chunk_per_failure(tmp_path):
    path = write(tmp_path, "vwo-selenium-regression_142.log", MAVEN_LOG)
    chunks = parse(path, "logs")
    summary = next(c for c in chunks if c.metadata["part"] == "build_summary")
    assert summary.metadata["job"] == "vwo-selenium-regression"
    assert summary.metadata["build_id"] == "142"
    assert summary.metadata["build_result"] == "FAILURE"
    assert "Tests run: 4, Failures: 2" in summary.text

    failures = [c for c in chunks if c.metadata["part"] == "failure"]
    assert len(failures) == 1, "the FAILED: line and the [ERROR] summary are the same failure"
    assert failures[0].metadata["exception_type"] == "org.openqa.selenium.TimeoutException"
    assert failures[0].metadata["test_name"] == "TestVWOLogin_03.testLoginPositiveVWO"
    assert failures[0].metadata["failure_signature"]


PLAYWRIGHT_LOG = """Started by GitHub push
[2026-04-09T11:03:04.950Z]   \u2718   3 [chromium] \u203a src/tests/e2e/e2e-checkout.spec.ts:30:5 \u203a @P0 Checkout \u203a should complete checkout (5.0s)
[2026-04-09T11:03:07.211Z]   \u2713   4 [chromium] \u203a src/tests/apiTests/booking-crud.e2e.spec.ts:22:5 \u203a create a booking (1.9s)
[2026-04-09T11:03:07.211Z]   \u2718   4 [chromium] \u203a src/tests/apiTests/booking-crud.e2e.spec.ts:22:5 \u203a create a booking (retry #1) (1.9s)
[2026-04-09T11:03:50.300Z]
[2026-04-09T11:03:50.300Z]   1) [chromium] \u203a src/tests/e2e/e2e-checkout.spec.ts:30:5 \u203a @P0 Checkout \u203a should complete checkout
[2026-04-09T11:03:50.301Z]     Error: expect(received).toBe(expected)
[2026-04-09T11:03:50.301Z]     Expected: 1
[2026-04-09T11:03:50.301Z]     Received: 2
[2026-04-09T11:03:50.311Z]   1 failed
[2026-04-09T11:03:50.311Z]   1 flaky
[2026-04-09T11:03:50.312Z]   14 passed (50.2s)
Finished: UNSTABLE
"""


def test_playwright_log_yields_failures_and_flaky_tests(tmp_path):
    """Regression: Playwright does not print 'FAILED:', so this used to yield nothing."""
    path = write(tmp_path, "playwright-e2e_88.log", PLAYWRIGHT_LOG)
    chunks = parse(path, "logs")
    assert chunks, "the whole log was previously dropped"

    summary = next(c for c in chunks if c.metadata["part"] == "build_summary")
    assert summary.metadata["build_result"] == "UNSTABLE"
    assert "14 passed" in summary.text
    assert "Flaky tests" in summary.text

    flaky = [c for c in chunks if c.metadata["part"] == "flaky"]
    assert len(flaky) == 1
    assert flaky[0].metadata["retries"] == 1
    assert "create a booking" in flaky[0].text

    failures = [c for c in chunks if c.metadata["part"] == "failure"]
    assert len(failures) == 1
    assert failures[0].metadata["test_file"] == "src/tests/e2e/e2e-checkout.spec.ts"
    assert "Expected: 1" in failures[0].text


SUREFIRE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="TestSuite" tests="4" failures="2" errors="0" skipped="0">
  <testcase classname="com.thetestingacademy.TestVWOLogin_03" name="testLoginPositiveVWO">
    <failure type="org.openqa.selenium.TimeoutException" message="Expected condition failed: waiting for //h6">
      at com.thetestingacademy.utils.WaitHelpers.visibilityOfElement(WaitHelpers.java:76)
    </failure>
  </testcase>
  <testcase classname="com.thetestingacademy.TestVWOLogin_03" name="test_negative_vwo_login"/>
</testsuite>
"""


def test_surefire_xml_summary_and_failure(tmp_path):
    path = write(tmp_path, "TEST-TestSuite_142.xml", SUREFIRE_XML)
    chunks = parse(path, "logs")
    summary = next(c for c in chunks if c.metadata["part"] == "build_summary")
    assert summary.metadata["tests_run"] == 4
    assert "Tests run: 4, Failures: 2" in summary.text
    failures = [c for c in chunks if c.metadata["part"] == "failure"]
    assert len(failures) == 1
    assert failures[0].metadata["test_name"].endswith("testLoginPositiveVWO")


def test_empty_file_is_reported_as_empty_not_as_a_crash(tmp_path):
    """The Playwright repo ships a 0-byte Dockerfile; it must not break the run."""
    path = tmp_path / "Dockerfile"
    path.write_text("", encoding="utf-8")
    assert parse(path, "code", doc_id="07_Source_Codes/pw/Dockerfile", repo="pw") == []
