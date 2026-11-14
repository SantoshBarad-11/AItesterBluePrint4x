# 📋 Task Plan — Jira-ID → Test Plan Creator

**Protocol:** B.L.A.S.T. Protocol 0 (Initialization)
**Status:** ✅ INITIALIZED — files created; awaiting Discovery Question answers + Blueprint approval
**Date:** 2026-09-02

---

## 🎯 North Star Goal

Build a tool that takes **one Jira Issue ID** (e.g. `PROJ-123`) as input and produces a **complete, structured Test Plan** (test suites, cases, priorities, acceptance criteria mapping, automation readiness) as output.

> "Enter a Jira ID → Get a professional Test Plan."

---

## 🗺️ Phases & Checklists

### 🟢 Protocol 0 — Initialization ✅ (IN PROGRESS)
- [x] Read `BLAST.md` and confirm protocol (master system prompt read: 80 lines)
- [x] Confirm project folder (`chapter_07_AI_Agent`, not `chapter_07_AI_Agents` — typo noted)
- [x] Create `task_plan.md` → Phases, goals, checklists
- [x] Create `findings.md` → Research, discoveries, constraints
- [x] Create `progress.md` → Working log (what/when/errors/results)
- [x] Create `LLM.md` → Schema thinking, rules, architecture invariants
- [ ] Answer the **5 Discovery Questions** (Phase 1.1) with the user
- [ ] Define the **Data Schema** (Input/Output JSON) in `LLM.md` / `gemini.md` → get user sign-off
- [ ] **HALT:** Do NOT write any scripts in `tools/` until Blueprint is approved

### ⚡ Phase 2 — L: Link (Connectivity) ⬜ NOT STARTED
- [ ] Verify Jira credentials exist in `.env`
- [ ] Run curl handshake against Jira REST API (`/rest/api/3/issue/{ID}`)
- [ ] Confirm the Jira instance type (Cloud v3 vs Server v2)
- [ ] Test JQL search endpoint returns expected issue
- [ ] Record response shape of a real issue → freeze the "normalized issue" schema
- [ ] **Do not proceed to full logic if Link is broken**

### ⚙️ Phase 3 — A: Architect (3-Layer Build) ⬜ NOT STARTED
- [ ] Write Technical SOPs in `architecture/` (inputs, tool logic, edge cases)
- [ ] Build deterministic Python fetcher in `tools/` (Layer 3)
- [ ] Build test-plan generation logic (Layer 2 routing)
- [ ] Build LLM-assisted prompt layer (only for non-deterministic synthesis)
- [ ] Validate output JSON against schema
- [ ] **Golden Rule:** If logic changes → update SOP first, then code

### ✨ Phase 4 — S: Stylize (Refinement & UI) ⬜ NOT STARTED
- [ ] Define delivery format (Markdown file / HTML / Slack / Notion / Gherkin?)
- [ ] Polish the generated Test Plan document
- [ ] Present sample output for user feedback

### 🚀 Phase 5 — T: Trigger (Deployment) ⬜ NOT STARTED
- [ ] Decide invocation method (CLI arg, Streamlit UI, cron/hook?)
- [ ] End-to-end test with a real Jira ID
- [ ] Hand over + document usage

---

## 🧭 Milestones / Definition of Done

| # | Milestone | Done when |
|---|-----------|-----------|
| M1 | Link verified | curl returns issue JSON for a real ID from `.env` creds |
| M2 | Schema frozen | Input + Output JSON schema approved by user |
| M3 | Fetcher works | `tools/fetch_jira.py PROJ-123` → normalized JSON in `.tmp/` |
| M4 | Plan generator works | normalized JSON → complete Test Plan (Markdown) |
| M5 | Stylized & delivered | Test Plan output reviewed & accepted |
| M6 | Trigger live | One command/click produces the final deliverable |

---

## ❓ Open Discovery Questions (need user answers — Phase 1)

1. **North Star:** Is the output a Markdown test-plan doc per issue, or also automation-ready test cases (Playwright)?
2. **Integrations:** Jira Cloud or Jira Server? Are credentials/API token ready? Any other tools (Slack, Notion)?
3. **Source of Truth:** The single Jira issue? Or also linked issues, subtasks, epics, and requirements docs?
4. **Delivery Payload:** Where does the test plan go? (file, folder, email, Jira comment back into the ticket?)
5. **Behavioral Rules:** Test plan depth (happy path only vs negative+edge), naming style, tone, any "Do Not" rules?

---

## ⛔ Current Guardrails

- No `tools/` scripts until Blueprint approved (Protocol 0 Halt rule)
- Business logic stays **deterministic (Python)**; LLM only for synthesis, never for facts
- Secrets only in `.env`, never committed
- All intermediate files go in `.tmp/`
- Schema-first: coding starts only after payload shapes are confirmed
