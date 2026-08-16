# Plan: Jira → Ollama/Groq AI Test Case Generator (Streamlit)

## Goal
Build a two-page Streamlit app inside `chapter_03_Local_TC_generator/src/` that:
1. Takes a natural-language request like "Create test cases for Jira PROJ-123" (or `vwo-49`)
2. Extracts the issue key, fetches the issue from Jira REST API
3. Loads the existing template `Templates/testcase_creator.md` (markdown-table format)
4. Sends Jira issue context + template to an LLM — **Ollama local by default, Groq as fallback/alternative**
5. Displays the generated test cases in a ChatGPT-like chat UI with copy + download
6. Page 2 = Settings form (Jira creds, Ollama, Groq, provider, template folder) backed by `.env`

## Decisions (confirmed with user)
- App code lives **directly in `src/`** (next to `FinetunePrompt.md`)
- **Reuse** `chapter_03_Local_TC_generator/Templates/testcase_creator.md` — app points at it via a configurable "Template Folder" (default `../Templates`), no duplication
- Test-case count comes from a **UI number input, default 10**; it replaces the `[NUMBER]` placeholder in the template
- `plan.md` copy placed in `src/` as a deliverable (this file)

## File Structure (all under `chapter_03_Local_TC_generator/src/`)
```
src/
├── app.py                      # Streamlit entry, 2 pages via st.navigation/st.Page
├── requirements.txt            # streamlit, requests, python-dotenv
├── .env.example                # placeholders only
├── .gitignore                  # logs/ ignored
├── README.md                   # setup + usage + troubleshooting
├── plan.md                     # this plan
├── config/__init__.py, config_manager.py
├── models/__init__.py, models.py
├── utils/__init__.py, logger.py, validators.py
├── jira/__init__.py, jira_client.py
├── llm/__init__.py, base.py, ollama_client.py, groq_client.py, llm_manager.py
├── prompts/__init__.py, prompt_builder.py
├── services/__init__.py, test_case_generator.py
└── logs/                       # app.log (gitignored)
```

## Module Details

### models/models.py
- `JiraIssue` dataclass: key, summary, description, issue_type, priority, status, components (list), labels (list), comments (list), url
- `LLMProvider` enum: `OLLAMA`, `GROQ`
- `GenerationResult` dataclass: provider, model, content, jira_key, generated_at
- `AppConfig` dataclass: jira_url, jira_email, jira_api_token, ollama_base_url, ollama_model, groq_api_key, groq_model, preferred_provider, template_folder

### config/config_manager.py
- `load_env()` — `dotenv.load_dotenv(src/.env)`, returns `AppConfig`
- `save_env(updates: dict)` — writes only non-empty values to `.env` with `dotenv.set_key` (preserves existing keys)
- `mask(secret)` → `"••••••••"` helper for UI
- `validate_config(cfg)` → list of user-friendly error strings

### utils/validators.py
- `is_valid_url(s)` (http/https only), `is_valid_email(s)`, `is_valid_jira_key(s)` (regex `^[A-Z][A-Z0-9_]+-\d+$`)
- `extract_jira_key(text)` — regex search, case-insensitive, uppercases (handles `vwo-49` → `VWO-49`)
- `validate_issue_key_or_raise(key)`

### utils/logger.py
- `get_logger(name)` — console + rotating file handler to `logs/app.log`
- `RedactingFilter(logging.Filter)` — scrubs configured secrets (JIRA_API_TOKEN, GROQ_API_KEY values) from every log record

### jira/jira_client.py
- `JiraClient(url, email, token)` — Basic auth (`email:token` base64), `requests.Session` with 15s timeout
- `fetch_issue(key) -> JiraIssue` — GET `{url}/rest/api/2/issue/{key}?expand=comments`; extracts fields + comment bodies
- `test_connection() -> (ok: bool, message: str)` — GET `{url}/rest/api/2/myself`
- Error mapping (never expose raw details): HTTP 401 → invalid email/token; 403 → no permission; 404 → issue not found; `requests.exceptions.ConnectTimeout` / `ConnectionError` → server unavailable; other → generic friendly message

### llm/base.py
- `class BaseLLM(ABC)`: `generate(prompt: str) -> str`, `is_available() -> bool`, `name` property
- `LLMError(Exception)` with user-friendly message

### llm/ollama_client.py
- `OllamaClient(base_url, model)` — default `http://localhost:11434`, model `gemma3:1b`
- `is_available()` — GET `{base_url}/api/tags`
- `generate(prompt)` — POST `{base_url}/api/generate` `{"model", "prompt", "stream": false}` → `response` field; raises `LLMError("Ollama is unavailable...")` on connection failure

### llm/groq_client.py
- `GroqClient(api_key, model="llama-3.3-70b-versatile")` — model configurable via `GROQ_MODEL` in `.env`
- `is_available()` — GET `https://api.groq.com/openai/v1/models` with bearer token
- `generate(prompt)` — POST `https://api.groq.com/openai/v1/chat/completions` `{"model", "messages":[{"role":"user","content":prompt}], "temperature":0.2}` → `choices[0].message.content`; uses only `requests` (no extra dep)

### llm/llm_manager.py
- `LLMManager(cfg)`
- `generate(prompt, preferred: str | None) -> GenerationResult` implementing the spec's selection logic:
  - explicit provider chosen → use it (error if unavailable/unconfigured)
  - else preferred provider (default Ollama) → if unavailable/errors → Groq if configured → else `LLMError` with "verify Ollama is running or select Groq"
- Caches client instances per config state

### prompts/prompt_builder.py
- `build_prompt(issue, template_text, count) -> str` with sections:
  `ROLE` / `TASK` (generate exactly N test cases) / `JIRA CONTEXT` (key, summary, type, priority, status, components, labels, description, acceptance criteria, comments) / `TEST CASE TEMPLATE` (template with `[NUMBER]` → count) / `TESTING RULES` (from template + "do not invent info, mark 'Not specified'") / `EXPECTED OUTPUT` (markdown table only)
- `replace_count(template, count)` — substitutes `[NUMBER]`
- Never includes credentials — only issue content

### services/test_case_generator.py
- `TestCaseGenerator(cfg)` orchestrating: extract+validate key → `JiraClient.fetch_issue` → load template from `template_folder/testcase_creator.md` (fallback to default path with clear error if missing) → `build_prompt` → `LLMManager.generate` → `GenerationResult`

### app.py (Streamlit)
- `st.set_page_config(page_title="AI Test Case Assistant", layout="wide")` + light custom CSS (chat bubbles)
- `@st.cache_resource` config loader; chat history in `st.session_state.messages`
- **Page 1 "AI Test Assistant"**: provider select (Auto / Ollama / Groq), TC count `st.number_input` (1–50, default 10), chat area with user/assistant bubbles, input box + **Send** button, quick-chip button **"create tc for vwo-49"** (matching the mockup screenshot), **Clear** button, copy button + `st.download_button` for the generated table, `st.spinner` during generation, error area showing friendly messages
- **Page 2 "Settings"**: form with Jira URL / Email / API Token (password, show-hide via `st.toggle` or checkbox), Ollama Base URL / Model, Groq API Key (password, show-hide), Groq Model, Preferred Provider select, Template Folder text input; buttons: **Save Configuration**, **Test Jira Connection**, **Test Ollama Connection**, **Test Groq Connection** (each hits the client's `test_connection`/`is_available` and shows a success/error toast)

## Supporting Files
- `requirements.txt`: `streamlit`, `requests`, `python-dotenv` (minimal per spec)
- `.env.example`: `JIRA_URL=`, `JIRA_EMAIL=`, `JIRA_API_TOKEN=`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=gemma3:1b`, `GROQ_API_KEY=`, `GROQ_MODEL=llama-3.3-70b-versatile`, `PREFERRED_PROVIDER=ollama`, `TEMPLATE_FOLDER=../Templates`
- `README.md`: Python setup, venv, `pip install -r requirements.txt`, Ollama install + `ollama pull gemma3:1b`, Groq key setup, `.env` config, `streamlit run app.py`, troubleshooting
- **Root `.gitignore` fix**: add `!.env.example` (current `.env.*` rule would ignore it)
- **`src/.gitignore`**: `logs/` (keeps app.log out of git)

## Implementation Order
1. Write `src/plan.md` (copy of this plan) — user-requested deliverable
2. Scaffold folders + `__init__.py` files, `requirements.txt`, `.env.example`, root `.gitignore` fix
3. `models/models.py` → `utils/validators.py` → `utils/logger.py`
4. `config/config_manager.py`
5. `jira/jira_client.py`
6. `llm/base.py` → `ollama_client.py` → `groq_client.py` → `llm_manager.py`
7. `prompts/prompt_builder.py` → `services/test_case_generator.py`
8. `app.py` (both pages)
9. `README.md`
10. Create `src/.env` from `.env.example` and fill with the credentials the user provides

## Verification
- `pip install -r requirements.txt` succeeds
- `streamlit run app.py` starts; both pages render; chat history persists during session
- Settings → Save writes `.env`; values masked after save; reload preserves them
- Test Jira Connection returns success with real creds; invalid creds show friendly error (no stack traces, no secrets in logs)
- Test Ollama Connection: success when Ollama running, friendly "unavailable" message otherwise
- Test Groq Connection: success with real key
- End-to-end: "Create test cases for vwo-49" (count 10) → table generated with template columns `| Test ID | Description | Pre-conditions | Steps | Expected Result | Priority |`; copy + download buttons work
- Fallback check: stop Ollama → request routes to Groq (when key present), else friendly error
- `git status` shows `.env` and `logs/` ignored, `.env.example` tracked
