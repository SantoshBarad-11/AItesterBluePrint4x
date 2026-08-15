# RICEPOT Prompt – VWO Login Page Test Plan

## RICEPOT Prompt (as specified)

**ROLE:** Senior QA Engineer / QA Architect with 10+ years of experience in web application, security, automation, and Agile testing.

**Instructions:** Create an industry-level Test Plan for the VWO Login Page. Cover functional, negative, security, usability, accessibility, compatibility, performance, and automation testing.

**CONTEXT:** Application: VWO | URL: https://app.vwo.com/#/login | The page authenticates registered users and provides access to the VWO application.

**EXPECTED:** Test objectives and scope; functional login scenarios; positive and negative test cases; field validation and boundary testing; authentication and authorization; error-message validation; password and session management; security testing; usability and accessibility; browser/device compatibility; responsive testing; performance considerations; regression, smoke, and sanity testing; test data and environment; entry and exit criteria; defect management; risks and mitigation; automation strategy (Selenium + Java + Maven + TestNG); CI/CD integration; test metrics and reporting.

**PARAMETERS:** Manual and automation testing. Prioritize Critical and High-risk scenarios. Use synthetic/masked test data. Cover Chrome, Edge, Firefox, and Safari. Include desktop and mobile/responsive testing. Do not invent unverified functionality — mark it `To Be Verified`. Follow industry-standard QA practices.

**OUTPUT:** Test Objectives | Scope | Testing Strategy | Key Test Scenarios | Security Testing | Compatibility Testing | Performance Testing | Automation Strategy | Test Environment & Data | Entry/Exit Criteria | Risks & Mitigation | Defect Management | Test Metrics | Final QA Sign-off Criteria.

**TONE:** Professional, concise, structured, and suitable for an enterprise-level QA/Test Plan. Focus on important and high-value testing areas.

---

## Verification Notes (before planning)

- `app.vwo.com` is a client-rendered SPA; live fetch returned only a loading screen, so login-form behavior was NOT directly observed.
- Public references confirm the login page contains: **Username/Email field, Password field, Login button, "Forgot Password?" link**.
- **No public/demo credentials exist** for the plan — test accounts are marked `To Be Verified`.
- All unverified behaviors are flagged **`To Be Verified`** throughout this plan. Nothing is invented.

---

# VWO LOGIN PAGE — TEST PLAN (v1.0)

| | |
|---|---|
| **Document Owner** | QA Lead |
| **Application** | VWO Login Page — https://app.vwo.com/#/login |
| **Version** | 1.0 |
| **Testing Type** | Functional, Negative, Security, Usability, Accessibility, Compatibility, Responsive, Performance, Automation |
| **Methodology** | Risk-based, hybrid (Manual + Automation), Agile/Scrum aligned |

## 1. Test Objectives

- Validate the login functionality against the defined business behavior (authenticate registered users and grant access to VWO).
- Verify field validation, error messages, authentication/authorization, and password/session management.
- Identify Critical and High-risk defects early — functional, security, and performance.
- Ensure consistent behavior across Chrome, Edge, Firefox, Safari (desktop) and mobile browsers.
- Establish a regression baseline via a Selenium + Java + Maven + TestNG automation suite integrated with CI/CD.

## 2. Scope

**In Scope**
- Login page UI, positive/negative login flows, field validation and boundary checks.
- Error-message validation, "Forgot Password?" flow, password masking, session behavior.
- Security testing of the login endpoint (injection, brute-force, session/credential handling).
- Usability, accessibility (baseline), browser/device compatibility, responsive layout.
- Performance of login page load and login transaction.
- Smoke, sanity, and regression cycles; automation framework and CI/CD integration.

**Out of Scope**
- Functional testing of VWO dashboards/features beyond the post-login landing page.
- Full-application load testing (login-focused performance only).
- Mobile native apps; mobile web browsers only.
- Non-English locale testing — `To Be Verified`.

## 3. Testing Strategy

- **Risk-based prioritization:** Critical/High scenarios executed first, in every cycle.
- **Hybrid approach:** Manual exploratory + scripted testing for UI/UX/accessibility; automation for repeatable regression.
- **Data-driven design:** Login scenarios parameterized with synthetic/masked test data.
- **Traceability:** Every scenario maps to a requirement or is explicitly flagged `To Be Verified`.
- **Continuous validation:** Smoke on every CI build; full regression nightly; targeted retest on defect fix.

## 4. Key Test Scenarios

| Scenario ID | Test Scenario | Test Type | Priority | Expected Result |
|---|---|---|---|---|
| TS_001 | Login with valid registered credentials | Functional (Positive) | Critical | User is authenticated and redirected to the VWO dashboard; session is created. |
| TS_002 | Login with valid email + incorrect password | Functional (Negative) | Critical | Login fails; credential error message shown; no session created. |
| TS_003 | Login with unregistered/unknown email | Functional (Negative) | Critical | Login fails; "invalid credentials" style message; no session. |
| TS_004 | Login with empty email field | Validation | High | Required-field validation message displayed. |
| TS_005 | Login with empty password field | Validation | High | Required-field validation message displayed. |
| TS_006 | Login with both fields empty | Validation | High | Validation messages shown for both fields. |
| TS_007 | Login with malformed email (no `@`/domain) | Validation/Boundary | High | Invalid-email-format validation message. |
| TS_008 | Boundary: email at max allowed length | Boundary | Medium | Behavior `To Be Verified` (accept/reject per server limit). |
| TS_009 | Email case-sensitivity check (UPPER/lower) | Functional | Medium | Behavior `To Be Verified`; must not create duplicate sessions. |
| TS_010 | Password field masking (no plaintext display) | Usability/Security | High | Password shown as masked dots; no plaintext visible. |
| TS_011 | "Forgot Password?" link navigation | Functional | High | Redirects to password recovery flow (`To Be Verified`). |
| TS_012 | Post-login session access (dashboard reachable) | Authentication/Authorization | Critical | Authenticated user can access dashboard; unauthenticated user cannot. |
| TS_013 | Session expiry / inactivity timeout | Session Management | Medium | Behavior `To Be Verified` (timeout value & redirect behavior). |
| TS_014 | "Remember me" / session persistence (if present) | Functional | Medium | Feature existence `To Be Verified`; if present, cookie/session persists as designed. |
| TS_015 | SQL injection payloads in email & password fields | Security | Critical | No auth bypass; payload treated as literal data; no SQL error leakage. |
| TS_016 | Brute-force: repeated failed logins (5+ attempts) | Security | Critical | Rate limiting/lockout/CAPTCHA `To Be Verified`; no unlimited retries. |
| TS_017 | XSS payload in email field | Security | High | Payload rendered as text, not executed; no script execution. |
| TS_018 | Keyboard-only login (Tab navigation + Enter submit) | Accessibility/Usability | Medium | Full flow operable via keyboard only. |
| TS_019 | Screen-reader labels on email/password/error elements | Accessibility | Medium | Behavior `To Be Verified` (aria/labels present). |
| TS_020 | Responsive layout at 360px, 768px, 1024px, 1440px | Responsive | High | Login form usable, no overflow/clipped elements on any width. |
| TS_021 | Login on Chrome, Edge, Firefox, Safari | Compatibility | High | Identical functional behavior and rendering. |
| TS_022 | Login page load time (p95) within SLO | Performance | High | Meets agreed SLO (`To Be Verified`); e.g., ≤3s page load. |
| TS_023 | Login transaction under concurrent load | Performance | High | No timeouts/errors at agreed concurrency (`To Be Verified`); error rate <1%. |
| TS_024 | Regression: full login suite after release | Regression | High | No functional/security regression vs baseline. |

## 5. Security Testing

- **Injection:** SQLi (TS_015) and XSS (TS_017) payloads on all input fields.
- **Brute-force protection:** Repeated failed attempts; lockout/rate-limit/CAPTCHA behavior `To Be Verified` (TS_016).
- **Credential handling:** Password masking, no plaintext password in DOM/network traffic (`To Be Verified`).
- **Session/cookie security:** Cookie flags (HttpOnly, Secure, SameSite) via DevTools — `To Be Verified`.
- **Transport security:** HTTPS enforcement; no credential submission over HTTP.
- **Auth bypass:** Parameter manipulation/back-navigation after logout — `To Be Verified`.
- **Error information leakage:** No stack traces/SQL details in error responses.

## 6. Compatibility Testing

| Dimension | Matrix |
|---|---|
| Desktop browsers | Chrome, Edge, Firefox, Safari (latest + 1 previous version) |
| Mobile browsers | Safari (iOS), Chrome (Android) |
| OS | Windows 11, macOS (latest), iOS, Android |
| Viewports | 360, 375, 768, 1024, 1440 px |

## 7. Performance Testing

- **Metrics:** Page load (p95), login transaction end-to-end, error rate, throughput.
- **Tests:** Single-user soak; concurrency of 50 users (`To Be Verified` — capacity unknown); 15-minute sustained run off-peak.
- **Targets (proposed, `To Be Verified`):** Login page load p95 ≤3s; transaction ≤3s; error rate <1%.
- **Tools:** JMeter (or Locust) + Browser DevTools/Lighthouse; results attached to the final report.

## 8. Automation Strategy

- **Stack:** Selenium + Java + Maven + TestNG.
- **Pattern:** Page Object Model (POM) — `LoginPage` class with locators as class properties and reusable action methods (`enterEmail()`, `enterPassword()`, `clickLogin()`).
- **Data-driven:** TestNG `@DataProvider` with synthetic/masked credentials; no hardcoded secrets — credentials injected from environment/vault.
- **Reporting:** Allure/ExtentReports; Log4j2 for structured logs.
- **Cross-browser:** Selenium Grid or cloud platform for Chrome/Edge/Firefox/Safari; headless mode for CI.
- **Flakiness control:** Explicit waits, retry analyzers, no hardcoded sleeps.
- **Test tiers:** `smoke` (PR), `regression` (nightly), `security` (weekly, dedicated test account).

## 9. Test Environment & Data

- **Environment:** Dedicated sandbox/demo account — availability `To Be Verified` (app.vwo.com is production; no destructive testing there).
- **Test data:** Synthetic/masked values only, e.g. `qa.login.001@testdata.local`, `qa.login.invalid@testdata.local`; **no real PII**; passwords stored in secrets manager, never in code/reports.
- **Data management:** Pre-created valid/invalid/locked accounts per test tier; cleaned after each cycle.

## 10. Entry / Exit Criteria

**Entry Criteria**
- Stable test environment and valid test account available.
- Test cases reviewed and approved; synthetic data prepared.
- Automation framework compiles and smoke suite passes on CI.

**Exit Criteria**
- 100% of Critical/High scenarios executed.
- Zero open Sev-1/Sev-2 defects (or approved deferral with documented risk).
- Automation regression baseline green; metrics report published.

## 11. Risks & Mitigation

| Risk | Impact | Mitigation |
|---|---|---|
| No dedicated test environment (production-only URL) | Destructive tests blocked; data pollution | Use sandbox/demo account; restrict destructive scenarios; document `To Be Verified` |
| Brute-force tests trigger account lockout | Blocks other tests | Dedicated throwaway test account; coordinate with admin |
| Unverified requirements (session, lockout, demo creds) | Wrong expected results | Explicit `To Be Verified` flags; validate against actual app first |
| Flaky UI automation | False failures | Robust waits, retries, stable selectors |
| Load tests hit rate limits / affect production | Degraded service | Off-peak scheduling; low concurrency; monitor alerts |

## 12. Defect Management

- **Tool:** Jira (or equivalent).
- **Severity:** Sev-1 Critical → Sev-4 Minor. **Priority:** P1–P4.
- **Lifecycle:** New → Triaged → In Progress → Fixed → Retest → Verified → Closed.
- **SLA (proposed):** Sev-1 fix/response same day; Sev-2 within 2 business days; Sev-3/4 next sprint.
- **Retest policy:** Defect fixes retested on both affected browser and full regression pass.

## 13. Test Metrics

- Pass/fail rate and execution progress (planned vs executed).
- Defect density (defects per scenario area); open defects by severity/priority.
- Automation coverage % (automated vs total regression cases).
- CI stability (flaky test rate, build pass rate).
- Escaped defect rate (defects found in production vs test).

## 14. Final QA Sign-off Criteria

- All Critical/High scenarios pass, or failures are documented and risk-accepted.
- No open Sev-1/Sev-2 defects without approved deferral.
- Automation regression baseline green; coverage targets met.
- Security scenarios executed and findings (if any) triaged.
- Test metrics report and sign-off approved by QA Lead before release.
