# Plan — n8n "Screenshot to Bug Reporter" AI Agent

## Problem

Manual QA bug filing is tedious and inconsistent. A tester has to look at a failing screen and
translate what they see into a structured bug report (summary, environment, steps, expected vs
actual, visual details, severity). This is where detail gets lost and time gets burned.

**Goal:** a tester uploads one UI screenshot in a browser form, and a complete Jira **Bug** issue
is created automatically — with the screenshot attached to the issue — in under a minute, with
zero typing.

## Deliverable

| Artifact | Location |
| --- | --- |
| n8n workflow export | `chapter_08_n8n/Agent/08_screenshot_Bugreporter_AIAgent.json` |
| This plan | `chapter_08_n8n/Agent/plan.md` |

Import via n8n → **Workflows → Import from File**.

## Target architecture

Deterministic linear chain (no agent/tool loop) — the report shape is enforced by a JSON schema,
so the output is always a valid, complete bug report the Jira node can consume directly.

```
Form Trigger (screenshot upload)
  → Basic LLM Chain  ──┬─ DeepSeek Chat Model (vision: deepseek-flash)
                       └─ Structured Output Parser (strict JSON schema)
  → Jira: create Bug issue  (project 10001 "QA Testing")
  → Merge                   (issue key + screenshot binary, position-wise)
  → Jira: add attachment    (screenshot binary → the new issue)
  → Form Ending page        (shows the created issue key)
```

### Nodes

| # | Node name | Type | typeVersion | Purpose |
| --- | --- | --- | --- | --- |
| 1 | `Screenshot Intake` | `n8n-nodes-base.formTrigger` | 2.2 | Public form page with a single required image file field (`Screenshot`). Emits the image as binary property `Screenshot`. |
| 2 | `Draft Bug Report (Vision)` | `@n8n/n8n-nodes-langchain.chainLlm` | 1.6 | Sends system instructions + the screenshot to the vision model; returns schema-validated JSON. |
| 3 | `DeepSeek Chat Model` | `@n8n/n8n-nodes-langchain.lmChatDeepSeek` | 1 | `deepseek-flash` (DeepSeek-V4.1-Flash, vision-capable). Credential type `deepSeekApi` — **not attached** in the file because the instance has none yet. |
| 4 | `Bug Report Schema` | `@n8n/n8n-nodes-langchain.outputParserStructured` | 1.3 | `schemaType: manual` + `inputSchema` — forces the model to return every field. |
| 5 | `Create Jira Bug` | `n8n-nodes-base.jira` | 1 | `resource: issue`, `operation: create`, project `10001` (QA Testing), issue type **Bug**, summary from `{{ $json.summary }}`, description built from the parsed fields. Credential `jiraSoftwareCloudApi` (`QqGlUliWG1fSi1X9`). |
| 6 | `Combine Issue + Screenshot` | `n8n-nodes-base.merge` | 3 | `mode: combine`, `combineBy: combineByPosition` — puts the uploaded screenshot binary back onto the item that carries the new issue `key` (see risk 7). |
| 7 | `Attach Screenshot` | `n8n-nodes-base.jira` | 1 | `resource: issueAttachment`, `operation: add`, `issueKey: "={{ $json.key }}"`, `binaryPropertyName: Screenshot`. |
| 8 | `Bug Filed (Form Ending)` | `n8n-nodes-base.form` | 1 | `operation: completion` — confirmation page with the new issue key and the fields the tester should verify. |
| 9 | `Flow`, `Setup Notes` (sticky) | `n8n-nodes-base.stickyNote` | 1 | In-canvas documentation: flow explanation, credentials, project/issue-type ids, prompt source. |

### Wiring
- `Screenshot Intake` → `Draft Bug Report (Vision)` (main) **and** → `Combine Issue + Screenshot` input 0
- `DeepSeek Chat Model` → `Draft Bug Report (Vision)` (`ai_languageModel`)
- `Bug Report Schema` → `Draft Bug Report (Vision)` (`ai_outputParser`)
- `Draft Bug Report (Vision)` → `Create Jira Bug`
- `Create Jira Bug` → `Combine Issue + Screenshot` input 1
- `Combine Issue + Screenshot` → `Attach Screenshot` → `Bug Filed (Form Ending)`

The Form Ending node auto-switches the trigger to "respond with a Form node" — `responseMode` is
deliberately **not** set on the trigger.

## Vision input

The screenshot is fed as an image block inside the human message:

```
messages.messageValues[0] = System  → role/policy instructions (SystemMessagePromptTemplate)
messages.messageValues[1] = Human   → messageType: imageBinary,
                                      binaryImageDataKey: "Screenshot",
                                      imageDetail: "high"
```

`promptType: 'define'` + `text: "<task instructions + formatting rules>"` supplies the actual
question; n8n appends that text to the same human message that carries the image.
`hasOutputParser: true` is set explicitly (required at typeVersion ≥ 1.4 to expose the parser input).

## Bug report schema

`schemaType: manual`, all fields `required`, `additionalProperties: false`, `strict`-safe
(no `minimum`/`pattern`/`format`/`minItems` — only `type`, `properties`, `required`, `items`, `enum`,
`description`) so the schema can never be rejected if the model node forwards it as a
`json_schema` response format.

| Field | Type | Notes |
| --- | --- | --- |
| `summary` | string | One-line bug title, `[Area] what is broken`. |
| `severity` | enum `S0`–`S4` | S0 = blocker … S4 = cosmetic. |
| `priority` | enum `P0`–`P4` | Matches the taxonomy in `Bug_Triage_Prompt.md`. |
| `category` | enum | Functional, UI/Visual, Performance, Accessibility, Data, Compatibility, Security, Other. |
| `environment` | string | `"Not visible in screenshot"` when the image gives no evidence. |
| `preconditions` | string | Required state before reproducing. |
| `stepsToReproduce` | array of string | Numbered by the model; ordered, literal steps. |
| `expectedResult` | string | What should have happened. |
| `actualResult` | string | What the screenshot shows happening. |
| `visualObservations` | array of string | Concrete visual evidence: labels, alignment, truncation, colour, broken images, layout, spacing. |
| `errorMessages` | string | Verbatim on-screen text, or `"None visible"`. |
| `missingInformation` | array of string | Everything a tester must fill in manually before filing. |

## Anti-hallucination rules (embedded in the system prompt)

The form collects **only** the screenshot, so the model must never invent environment, URLs, build
numbers, test data, or steps that aren't provable from the image. Aligned with
`chapter_01_LLM_BASICS/ANTI-HALLUCINATION.rules.md` and the "never invent facts / Missing
Information" rule in `Bug_Triage_Prompt.md`:

- Read the screenshot; describe only what is objectively visible.
- No plausible-sounding but unverifiable detail — use `"Not visible in screenshot"` / `"None visible"`.
- Steps to reproduce may include the action the screenshot implies, but must be marked as inferred
  in `missingInformation` when not certain.
- Never state a URL, version, browser, or OS that isn't shown in the image.
- If the image isn't a UI screenshot at all, say so via `missingInformation` and keep severity low.

## Credentials

| Credential | n8n name | id | Status |
| --- | --- | --- | --- |
| `deepSeekApi` | *(to be created)* | *(none)* | **Missing — must be created on your instance.** Used by `DeepSeek Chat Model`. Needs an API key from `platform.deepseek.com`; the base URL `https://api.deepseek.com` is pre-filled and hidden on the credential. |
| `jiraSoftwareCloudApi` | Jira SW Cloud account | `QqGlUliWG1fSi1X9` | Reused — already present. Used by both Jira nodes. |

## The brain — model `deepseek-flash`

The workflow has exactly **one** LLM: the `DeepSeek Chat Model` node (`lmChatDeepSeek` 1), attached to
`Draft Bug Report (Vision)` over the `ai_languageModel` port.

| Property | Value |
| --- | --- |
| Provider | DeepSeek, through the native `lmChatDeepSeek` node. Base URL `https://api.deepseek.com` (pre-filled and hidden on the credential). |
| Model id | `deepseek-flash` |
| Why this one | Chosen by the user after `gpt-5-mini` failed on their instance. `deepseek-flash` is the name DeepSeek documents today for the Flash tier. |
| Underlying model | `deepseek-flash` now serves **DeepSeek-V4.1-Flash**. `deepseek-v4-flash` (and `deepseek-v4-flash-vision-exp`) is a **retired alias** that DeepSeek still accepts and routes to the same endpoint — either value works, and `deepseek-flash` keeps the node's dropdown consistent with `GET /models`. |
| Vision | Confirmed: DeepSeek's model table marks **Vision ✓** for `deepseek-flash`. The node is built on `@langchain/openai`'s `ChatOpenAI` pointed at `https://api.deepseek.com`, so the existing `imageBinary` message with `imageDetail: high` serialises as an `image_url` content part exactly as it did with `lmChatOpenAi`. **`deepseek-v4-pro` does *not* accept images** — never swap to it for this flow. |
| Cost | Per 1M tokens: cache-miss input $0.15 off-peak / $0.30 peak; output $0.60 off-peak / $1.20 peak; cache-hit input $0.003 / $0.006. Off-peak is half of peak; peak hours are 01:00–04:00 and 06:00–10:00 UTC, Mon–Fri. |
| Limits | 2500 concurrent requests. JSON output, tool calls, files API, context caching and thinking mode are supported. |
| Options | `options: {}` — temperature (node default 0.7) and max tokens (node max 32768) are left at the defaults. |

Two structural differences from the node it replaced:

- **`model` is a plain string** (`"deepseek-flash"`), not a resource locator. `lmChatDeepSeek` declares
  `model` as `type: 'options'` whose `loadOptions` fills from `GET /models`, so there is no
  `__rl` / `mode` / `value` wrapper — and no `builtInTools` field, which only exists on `lmChatOpenAi`.
- **`typeVersion` is 1** — the DeepSeek node has only ever shipped version 1.

### Credential required

There is **no `deepSeekApi` credential on the instance** (the repo only shows `openAiApi`, `groqApi`,
`jiraApi`, `jiraSoftwareCloudApi` and `googleSheetsOAuth2Api`), so the node is shipped **without** a
`credentials` block rather than with a placeholder id that could never resolve. On import, open the
node once and select or create a **DeepSeek** credential:

| Field | Value |
| --- | --- |
| Credential type | `deepSeekApi` |
| `apiKey` | your DeepSeek API key (create one at `platform.deepseek.com`) |
| `url` | hidden, defaults to `https://api.deepseek.com` — leave as is |
| Test | `GET /models` — the same endpoint that populates the model dropdown |

The workflow will not execute until that credential is attached.

The model list is **not** hardcoded: the `model` field loads its options from the credential's
`/models` endpoint, so the dropdown always matches what the key can actually call. Moving to another
*vision-capable* DeepSeek model is a one-field change.

`Bug Report Schema` (`outputParserStructured` 1.3) is **not** a second brain — it is the output
contract that constrains what this one model is allowed to return.

## Confirmed decisions

1. Destination is a **Jira issue** (Git repo wording in the original blurb is superseded).
2. Trigger is a **Form Trigger with a real file upload** (browser page, not a raw webhook).
3. Architecture is the **deterministic chain**: vision LLM → structured parser → Jira create.
4. Jira target: project id `10001` ("QA Testing"), issue type **Bug**.
5. Report depth: **full** bug report (environment, preconditions, numbered steps, expected vs
   actual, visual details, severity, priority).
6. Screenshot **is attached** to the created issue.
7. Form asks for the **screenshot only** — no extra text fields.

## Node version compatibility (verified against n8n 2.38.7)

n8n `2.38.7` ships `n8n-nodes-base@2.38.2` and `@n8n/n8n-nodes-langchain@2.38.2`; every `typeVersion`
in the workflow was checked against those published packages.

| Node | `typeVersion` used | Newest in 2.38.7 | Note |
| --- | --- | --- | --- |
| `Screenshot Intake` (`formTrigger`) | 2.2 | 2.6 | Pinned on purpose: from 2.4 the file-field binary key is normalised differently, which would break `binaryPropertyName: Screenshot`. |
| `Draft Bug Report (Vision)` (`chainLlm`) | 1.6 | 1.9 | 1.6–1.9 share the `promptType` / `messages` / image-binary shape used here. |
| `DeepSeek Chat Model` (`lmChatDeepSeek`) | 1 | 1 | Only version this node ever shipped. `model` is an options list populated from `GET /models`. |
| `Bug Report Schema` (`outputParserStructured`) | 1.3 | 1.3 | Newest. |
| `Create Jira Bug`, `Attach Screenshot` (`jira`) | 1 | 1 | The Jira node only ever shipped **version 1** (the package contains `Jira/Jira.node.js` and `Jira/__schema__/v1.0.0/` — there is no v2). |
| `Combine Issue + Screenshot` (`merge`) | 3 | 3.2 | `combine` / `combineByPosition` parameters are unchanged between 3 and 3.2. |
| `Bug Filed (Form Ending)` (`form`) | 1 | 2.5 | Pinned on purpose: 2.3+ switches the completion operation to dynamic form fields. |

Parameter names were checked against the same packages: `resource: issue` + `operation: create`
(`project`, `issueType`, `summary`, `additionalFields.description`) and `resource: issueAttachment`
+ `operation: add` (`issueKey`, `binaryPropertyName`) are the Jira v1 parameter names.

## Assumptions, risks and mitigations

| # | Risk | Mitigation |
| --- | --- | --- |
| 1 | Jira **Bug** numeric issue-type id is instance-specific and could not be read from source. | The `issueType` resource locator is imported with cached name `Bug`; if n8n shows a red field, re-select "Bug" from the dropdown once (the workflow then stores the correct id). |
| 2 | `chainLlm` 1.6 is newer than anything used in this repo. | It is present in n8n releases from Dec 2025 onward (same era as the `agent` 3.1 node already used in `02_Create_Jira_Ticket_AIAgent.json`). Fallbacks: `1.4` (identical behaviour here, since an output parser is attached) or `1.9`. |
| 3 | File-upload binary key naming (`Screenshot` vs `Screenshot_0`). | Set `multipleFiles: false` so the key is exactly `Screenshot`; label matches the binary key. |
| 4 | Jira `issue:create` description handling. | Description is supplied as plain Markdown text in `additionalFields.description`, the same field the working `02_…` workflow uses. |
| 5 | Model may still return prose around the JSON. | The Structured Output Parser retries and repairs; `ChainLlm` ≥1.6 unwraps the parsed object so `$json.summary` etc. are top-level. |
| 6 | No n8n instance available to execute the workflow here. | Validation = JSON parse + structural integrity check (`ConvertFrom-Json`, node/connection cross-check). Live run happens on the user's instance after import. |
| 7 | Jira `issue:create` returns only `id`, `key`, `self` (`helpers.returnJsonArray(responseData)`) — the incoming binary is **not** forwarded, so the attachment step would have nothing to upload. | `Combine Issue + Screenshot` (Merge v3, `combineByPosition`) re-joins the trigger's `Screenshot` binary with the create response. Verified against upstream `Merge/v3/actions/mode/combineByPosition.ts`: binary is merged across inputs and json clashes default to a plain deep merge (no `_1`/`_2` suffixes when `options` is empty). |
| 8 | The Form Ending node renders its confirmation page from the **webhook** context of the paused execution, where `$json` is the request data, not the previous node's output (and `Attach Screenshot` returns the Jira attachment response, which has no `key`). | `completionTitle` / `completionMessage` use named-node references only (`$('Create Jira Bug').first().json.key`, `$('Draft Bug Report (Vision)').first().json.*`). Message markup is limited to tags on the `sanitizeHtml` allow-list (`strong`, `a`, `code`, headings…) and newlines are used for line breaks (`white-space: pre-line`). |
| 9 | The workflow ships with **no credential** on the model node, and the instance has no `deepSeekApi` credential, so the first run fails until one is created. | Documented in the node's sticky note, in the "Credential required" table above and in validation step 4. Related: `deepseek-flash` is served by DeepSeek-V4.1-Flash and `deepseek-v4-flash` is a retired alias for the same endpoint — both values are valid, but `deepseek-v4-pro` would break the flow because it rejects image input. |

## Validation steps

1. `Get-Content … 08_screenshot_Bugreporter_AIAgent.json | ConvertFrom-Json` — must parse.
2. Assert every connection source/target name exists in `nodes[]`.
3. Assert `ai_languageModel` / `ai_outputParser` connections point at nodes 3 and 4.
4. Assert both Jira nodes carry the `jiraSoftwareCloudApi` credential and that the LLM node carries **no** `credentials` block (a `deepSeekApi` credential has to be attached on the instance before the first run).
5. Assert `settings` / `meta` match the other exports in this chapter.
6. Assert the Merge node is `combine`/`combineByPosition`/`numberInputs: 2` and receives inputs 0 and 1.
7. Assert no Form Ending expression uses `$json` (webhook context) and that the message only contains allow-listed HTML tags.
8. Assert every `typeVersion` is a version the node actually registers, and that the Jira nodes use `typeVersion: 1`.
9. Assert the LLM node points at a **vision-capable** model (`deepseek-flash`, Vision ✓ in DeepSeek's model table) and that its `model` value is a plain string — the DeepSeek node has no resource locator for `model`.

## Out of scope

- No GitHub issue creation (user chose Jira).
- No Jira custom-field mapping, no screenshot annotation, no multi-image batches.
- No changes to any existing workflow in `chapter_08_n8n/Agent/`.
