# pw plan — Playwright Salesforce Login Framework (RICE POT)

## What I Understand From This RICE POT Prompt

This is a **structured code-generation prompt** using the RICE POT framework, adapted from the Selenium/Java reference to **Playwright + TypeScript + Page Object Model**. Here's the decoded intent:

| Component | What It's Asking For |
|---|---|
| **R**ole | Senior QA architect persona (15yr, CRM/Salesforce domain) — biases output toward production patterns |
| **I**nstructions | Enterprise Playwright + TypeScript framework; valid + invalid login tests; lifecycle hooks (`beforeEach`/`afterEach`); robust exception handling; POM with constructor initialization and reusable action methods; stable locators only (`getByRole`/`getByLabel`/`data-testid`) |
| **C**ontext | Target: `login.salesforce.com/?locale=in` (Indian locale, may serve different HTML). Login has username, password, submit, remember-me. Credentials from env vars, never hardcoded |
| **E**xample | Shows the exact code pattern expected — POM class with `readonly` locators, constructor `page` injection, action methods like `doLogin()` |
| **P**arameters | External credentials provided separately; production-grade precision; 30s action timeouts |
| **O**utput | Exactly 3 code files + Playwright project config. No explanations, no comments, no fluff |
| **T**one | Terse, precise, enterprise-grade. No `waitForTimeout`, no bad practices |

**The core tension**: "Enterprise-level framework" implies many files (base classes, utilities, config), but "Output: 1 Page Object, 2 Playwright test scripts, Playwright project configuration" caps the deliverable count. This plan resolves it by building a full enterprise scaffold but keeping the user-facing deliverable focused on the 3 core files + `playwright.config.ts`.

---

## Plan: Salesforce Login Playwright Framework (RICE POT)

**TL;DR** — Build inside `chapter_02_Prompt_Eng/RICE_POT_PlaywrightFramework/`. Deliver: 1 Page Object (stable-role locators), 2 Playwright test scripts (valid + invalid login), `playwright.config.ts`, plus `.env.example` for credentials.

### Phase 0: Verify Environment

| Step | What | Depends On |
|---|---|---|
| 0 | Check `node --version` / `npm --version` are available on the machine | — |

### Phase 1: Scaffolding

| Step | What | Depends On |
|---|---|---|
| 1 | Create directory `chapter_02_Prompt_Eng/RICE_POT_PlaywrightFramework/` | — |
| 2 | `npm init -y`, then `npm install -D @playwright/test` and `npx playwright install chromium` | Step 1 |

### Phase 2: Config

| Step | What |
|---|---|
| 3 | `playwright.config.ts` — Chromium project, headless default, 30s `timeout` / `expect.timeout`, `baseURL: https://login.salesforce.com/?locale=in`, testDir `./tests`, reporter `list`, fullyParallel false (auth state shared) |
| 4 | `.env.example` — `PLAYWRIGHT_USERNAME=`, `PLAYWRIGHT_PASSWORD=` (real `.env` gitignored; values provided separately) |

### Phase 3: Page Object

| Step | What |
|---|---|
| 5 | `pages/LoginPage.ts` — `readonly` locator properties (`getByLabel('Username')`, `getByLabel('Password')`, `getByRole('button', { name: 'Log In' })`, remember-me checkbox), constructor `(page: Page)`, action methods `goto()`, `doLogin(user, pass)`, `checkRememberMe()`, `getErrorMessage()` |

### Phase 4: Test Scripts

| Step | What | Tests |
|---|---|---|
| 6 | `tests/validLogin.spec.ts` — beforeEach navigates to login page; test 1: valid credentials land on home/app launcher; test 2: remember-me checked persists; test 3: login form renders (fields + button visible) | 3 valid |
| 7 | `tests/invalidLogin.spec.ts` — test 1: wrong password shows error; test 2: empty username; test 3: empty password; test 4: both empty; test 5: invalid email format | 5 invalid |

### Phase 5: Verification

| Step | What |
|---|---|
| 8 | `npx playwright test --list` — both spec files discovered, 8 tests total |
| 9 | `npx tsc --noEmit` — zero type errors |
| 10 | Grep checks: no `waitForTimeout`, no hardcoded credentials, no comments in spec/page files, no CSS-chain/nth() locators |

### Key Decisions

- **Role/label locators over XPath** — the reference's xpath-only rule maps to Playwright's `getByRole`/`getByLabel`/`data-testid`; they are the stable, non-brittle equivalent.
- **`.env` for credentials** — no hardcoding; `.env.example` committed, real values supplied externally.
- **8 total test cases** — 3 valid + 5 invalid, covering happy path and edge cases.
- **Playwright auto-waiting** — replaces explicit waits; `expect().toPass()` for flaky assertions; zero `waitForTimeout`.

### Further Considerations

1. **CAPTCHA/SSO risk**: If the target Salesforce org has CAPTCHA or SSO, automated login will fail. Known limitation — document it in the README if needed.
2. **Headless vs headed**: `headless` flag in config; set `false` for local debugging.
3. **Cross-browser**: Config structure supports adding WebKit/Firefox projects later.

---

This is the plan for the Playwright POM implementation.
