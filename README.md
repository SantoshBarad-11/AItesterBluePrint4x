# AI Tester Blueprint 4x

A blueprint / framework for AI-driven testing workflows. This repo contains a structured curriculum and reusable assets for building AI-assisted test automation: LLM fundamentals, prompt-engineering templates, and complete Selenium / Playwright framework examples generated from those prompts.

## Repository Structure

```
├── chapter_01_LLM_BASICS/          # LLM fundamentals & guardrails
│   └── ANTI-HALLUCINATION.rules.md # Strict verification rules for QA prompts
├── chapter_02_Prompt_Eng/          # Prompt engineering curriculum
│   ├── 00_Task1.md                 # Sample task: Salesforce login Selenium code
│   ├── 01_RICE_POT_Template.md 
    # RICE POT prompt framework (role/instructions/context/example/params/output/tone)
│   ├── 02_RICEPOT_*_VWO_*.md       # RICEPOT prompts for VWO login test plan & test cases
│   ├── 03_RICEPOT_Prompt_10_VWO_Login_Test_Cases.md
│   ├── prompt_templates/           # Reusable prompt templates
│   │   ├── stlc/                   # STLC templates (PRD→tests, API tests, negative tests, regression)
│   │   ├── API Testing Prompts/    # API testing templates (suite, validation, auth, contract, performance, errors)
│   │   └── RTCFR AND RICE POT/     # Bug report & classification templates
│   ├── Practice/                   # Practice exercises
│   ├── Project1_Sel_Framework_Ricepot/   # Selenium + Java + Maven + TestNG framework
│   └── Project2_PW_Framework_Ricepot/    # Playwright + TypeScript framework
├── agent/skills/                   # Agent skills (caveman family, etc.)
└── skills-lock.json                # Locked skill versions
```

## Chapter 1 — LLM Basics

- **`ANTI-HALLUCINATION.rules.md`** — a system prompt that constrains a QA assistant to verifiable facts only: no invented features, APIs, or behavior; every assertion traceable to provided input; explicit "Insufficient information" responses; and a mandatory self-validation step.

## Chapter 2 — Prompt Engineering

The chapter demonstrates a complete prompt-to-framework workflow:

1. **RICE POT template** (`01_RICE_POT_Template.md`) — the core prompting framework: **R**ole, **I**nstructions, **C**ontext, **E**xample, **P**arameters, **O**utput, **T**one. The worked example generates an enterprise Salesforce login automation framework.
2. **Worked examples** — VWO login page test plan and 10 test cases generated via RICEPOT prompts.
3. **Reusable prompt templates** — organized by category:
   - **STLC**: PRD → test cases, API test case generation, negative-only tests, regression test suites, test case creator.
   - **API Testing**: full suites, validation, authentication, contract, performance, and error-handling tests.
   - **Bug reporting (RTCFR / RICE POT)**: bug reports from evidence, bug classification, chain-of-thought bug analysis, notes → bug report conversion, regression suites.

## Generated Frameworks

Two complete test-automation frameworks built from the prompts:

- **Project 1 — Selenium Advance Framework** (`RICE_POT_SeleniumAdvanceFramework/`): Java + Maven + TestNG, PageFactory with `@FindBy`, xpath-only selectors, `doLogin()` action method.
- **Project 2 — Playwright Advance Framework** (`Rice_pot_Pw_Advance_Framework/`): Playwright + TypeScript, page objects under `pages/`, tests under `tests/`, `playwright.config.ts`.

## Getting Started

1. Review `chapter_01_LLM_BASICS/ANTI-HALLUCINATION.rules.md` to understand the verification rules.
2. Read `chapter_02_Prompt_Eng/01_RICE_POT_Template.md` to learn the prompting framework.
3. Browse the templates in `chapter_02_Prompt_Eng/prompt_templates/` and adapt them to your project.
4. Use `Project1` (Selenium) or `Project2` (Playwright) as starting points for your own automation.

## Prompt Template Quick Reference

| Area | Templates |
|------|-----------|
| STLC | PRD→Test Cases · API Test Cases · Negative Tests · Regression Suite · Test Case Creator |
| API Testing | Suite · Validation · Auth · Contract · Performance · Error Handling |
| Bug Reports | From Evidence · Classification · Chain-of-Thought Analysis · Notes→Report · Regression |
