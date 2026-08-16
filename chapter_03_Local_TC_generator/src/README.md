# AI Test Case Assistant

A two-page Streamlit app that generates QA test cases from Jira issues using a local **Ollama** LLM by default, with **Groq** as an optional fallback or alternative.

```
UI
 ↓
Request Parser (extracts issue key, e.g. VWO-49)
 ↓
Jira Client (REST API, email + API token)
 ↓
Template Loader (Templates/testcase_creator.md)
 ↓
Prompt Builder (ROLE / TASK / JIRA CONTEXT / TEMPLATE / RULES / OUTPUT)
 ↓
LLM Manager
 ├── Ollama (local, default)
 └── Groq (fallback / alternative)
 ↓
Test Case Generator
 ↓
UI Output (chat, copy, download)
```

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com/) installed and running (for the default provider)
- A Jira account with an [API token](https://id.atlassian.com/manage-profile/security/api-tokens)
- (Optional) A [Groq API key](https://console.groq.com/keys) for fallback

## Setup

```bash
# 1. Create a virtual environment
cd chapter_03_Local_TC_generator/src
python -m venv .venv

# 2. Activate it
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (cmd):
.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Pull the default Ollama model
ollama pull gemma3:1b
```

## Configuration

Create `.env` in `src/` (copy from `.env.example`) or fill the **Settings** page in the app:

```env
JIRA_URL=https://your-company.atlassian.net
JIRA_EMAIL=user@company.com
JIRA_API_TOKEN=your_jira_api_token

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3:1b

GROQ_API_KEY=gsk_...
GROQ_MODEL=llama-3.3-70b-versatile

PREFERRED_PROVIDER=ollama
TEMPLATE_FOLDER=../Templates
```

- `JIRA_URL` must use `https://` for Atlassian cloud instances.
- `TEMPLATE_FOLDER` points to `chapter_03_Local_TC_generator/Templates/`, which contains
  `testcase_creator.md` — the markdown-table test case template the LLM must follow.
- Secrets are stored only in `.env` (gitignored). Never commit `.env`.

## Run

```bash
streamlit run app.py
```

Open the printed local URL (default `http://localhost:8501`).

### Usage

**AI Test Assistant page**
1. Choose provider: **Auto** (Ollama first, Groq fallback), **Ollama**, or **Groq**.
2. Set the number of test cases (default 10).
3. Type `Create test cases for Jira VWO-49` (or click **⚡ create tc for vwo-49**) and press **Send**.
4. Copy or download the generated markdown table.

**Settings page**
- Enter Jira / Ollama / Groq configuration and **Save Configuration**.
- Use the three connection tests to verify Jira, Ollama, and Groq before generating.

## Sample Usage

```text
Jira Issue: VWO-49
Provider:   Ollama (auto)
Model:      gemma3:1b
Request:    Create test cases for VWO-49
Count:      10

Output:     | Test ID | Description | Pre-conditions | Steps | Expected Result | Priority |
```

## Project Structure

```
src/
├── app.py                      # Streamlit entry point (2 pages)
├── requirements.txt
├── .env.example
├── config/config_manager.py    # .env load/save, validation, masking
├── jira/jira_client.py         # Jira REST API client
├── llm/
│   ├── base.py                 # BaseLLM interface, LLMError
│   ├── ollama_client.py
│   ├── groq_client.py
│   └── llm_manager.py          # provider selection + fallback
├── prompts/prompt_builder.py   # structured prompt construction
├── services/test_case_generator.py
├── models/models.py            # dataclasses
└── utils/
    ├── logger.py               # rotating logs + secret redaction
    └── validators.py           # URL/email/issue-key validation
```

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Ollama is unavailable` | Start Ollama (`ollama serve`), or select Groq in the UI. |
| `Ollama returned an empty response` | The model is not pulled: `ollama pull gemma3:1b`. |
| `Jira authentication failed` | Check Jira Email + API Token in Settings; token must be an API token, not a password. |
| `Jira resource not found` | Verify the issue key exists and you have permission; confirm `JIRA_URL`. |
| `Test case template not found` | Ensure `TEMPLATE_FOLDER` points at the folder containing `testcase_creator.md`. |
| Port already in use | Run with a different port: `streamlit run app.py --server.port 8502`. |

Logs (with secrets redacted) are written to `src/logs/app.log`.
