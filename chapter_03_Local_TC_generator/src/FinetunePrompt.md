# ROLE

You are a **Senior Python Full-Stack Engineer, QA Automation Architect, Jira API Integration Specialist, and LLM Application Developer** with extensive experience building enterprise-grade AI-powered QA applications.

Design and implement a **simple, production-ready two-page Python web application** that integrates Jira with a locally hosted Ollama LLM and provides Groq as an optional fallback LLM.

# INSTRUCTIONS

Build the application with the following core objective:

The user will provide:

* Jira URL
* Jira Email ID
* Jira API Token
* Optional Groq API Token
* Jira Issue ID, for example `PROJ-123`

The application must allow the user to enter a natural-language request such as:

> "Create test cases for Jira ticket PROJ-123."

The application must then:

1. Parse the user's request.
2. Identify the Jira Issue ID.
3. Connect to Jira using the configured Jira URL, email ID, and API token.
4. Fetch the Jira issue details automatically.
5. Extract relevant information such as:

   * Summary
   * Description
   * Acceptance Criteria
   * Issue Type
   * Priority
   * Components
   * Labels
   * Comments, when relevant
6. Load the predefined test-case template from the application's `template` folder.
7. Send the Jira information and template instructions to the configured LLM.
8. Use **Ollama locally by default**.
9. Use **Groq API as a fallback or selectable alternative** when Ollama is unavailable or the user chooses Groq.
10. Generate test cases strictly according to the selected template.
11. Display the generated result in a clean, ChatGPT-like interface.
12. Allow the user to copy or download the generated test cases.

The application should be simple, modular, maintainable, and easy for a QA engineer to run locally.

# CONTEXT

## Application Architecture

Create a **two-page application**.

### Page 1 — AI Test Case Assistant

Provide a ChatGPT-like interface containing:

* Application title
* LLM provider selector:

  * Ollama
  * Groq
* Chat/input area
* Send button
* Clear button
* Generated response area
* Jira Issue ID input, when required
* Loading/progress indicator
* Error message area

Example user interaction:

```text
User:
Create test cases for Jira PROJ-123.

Application:
1. Detect PROJ-123
2. Fetch PROJ-123 from Jira
3. Read the issue information
4. Load the test-case template
5. Send structured data to the LLM
6. Generate test cases
7. Display the result
```

The interface should resemble a simple conversational AI assistant rather than a traditional enterprise form.

### Page 2 — Settings / Configuration

Create a configuration screen containing:

```text
Jira URL
Jira Email
Jira API Token
Ollama Base URL
Ollama Model
Groq API Key
Preferred LLM Provider
Template Folder
```

Provide:

* Save Configuration
* Update Configuration
* Test Jira Connection
* Test Ollama Connection
* Test Groq Connection
* Show/Hide secret values

Sensitive values such as API tokens and API keys must not be displayed in plain text unnecessarily.

Configuration should be stored securely in a local configuration mechanism such as `.env` or an appropriately protected configuration file.

Do not hard-code credentials or tokens in Python source code.

# EXAMPLES

## Example User Request

```text
Create test cases for Jira PROJ-456.
```

Expected workflow:

```text
PROJ-456
   ↓
Jira REST API
   ↓
Fetch Issue
   ↓
Extract Issue Details
   ↓
Load Test Case Template
   ↓
Build LLM Prompt
   ↓
Ollama Gemma 3 1B
   ↓
Generate Test Cases
   ↓
Display Results
```

## Example Test Case Template

The application should support an external template such as:

```text
Test Case ID:
Test Scenario:
Test Case Description:
Preconditions:
Test Data:
Test Steps:
Expected Result:
Priority:
Test Type:
```

The application must not permanently hard-code the test-case format. The template should be read dynamically from the `template` folder so that the user can modify it later.

## Example Configuration

```env
JIRA_URL=https://your-company.atlassian.net
JIRA_EMAIL=user@company.com
JIRA_API_TOKEN=your_jira_token

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3:1b

GROQ_API_KEY=your_groq_api_key
```

## Example LLM Selection Logic

```text
Preferred Provider = Ollama
        ↓
Is Ollama available?
   ├── YES → Use Ollama
   └── NO
        ↓
Is Groq configured?
   ├── YES → Use Groq
   └── NO → Display clear error
```

The application should also allow the user to explicitly select Groq instead of relying only on automatic fallback.

# PARAMETERS

## Technology

Use:

* Python 3.x
* Streamlit or another lightweight Python web framework
* Jira REST API
* Ollama local API
* Groq API
* `.env` configuration
* Modular Python architecture

Prefer **Streamlit** because the application is intended to be simple, locally runnable, and easy to maintain.

## Required Project Structure

Use a structure similar to:

```text
jira-ai-test-generator/
│
├── app.py
├── requirements.txt
├── .env.example
├── README.md
│
├── config/
│   └── config_manager.py
│
├── jira/
│   └── jira_client.py
│
├── llm/
│   ├── ollama_client.py
│   ├── groq_client.py
│   └── llm_manager.py
│
├── prompts/
│   └── prompt_builder.py
│
├── template/
│   └── test_case_template.txt
│
├── services/
│   └── test_case_generator.py
│
├── models/
│   └── models.py
│
└── utils/
    ├── logger.py
    └── validators.py
```

You may improve the structure when there is a clear architectural benefit.

## Jira Integration

Use Jira REST APIs to retrieve issue information.

Support authentication using:

```text
Jira Email + Jira API Token
```

Handle:

* Invalid Jira credentials
* Invalid Jira URL
* Issue not found
* Unauthorized issue access
* Jira timeout
* Jira server unavailable
* Missing Issue ID
* Invalid Issue ID

Do not expose Jira tokens in logs or UI output.

## Ollama Integration

Ollama must be the default local LLM.

Default configuration:

```text
Base URL: http://localhost:11434
Model: gemma3:1b
```

The model name must be configurable.

The application should verify that Ollama is available before sending a request.

Do not assume that Ollama will always be running.

## Groq Integration

Groq must be implemented as an alternative/fallback provider.

The Groq API key must be configurable and must never be hard-coded.

The LLM layer should use a common interface so that the rest of the application does not depend directly on either Ollama or Groq.

For example:

```python
generate(prompt: str) -> str
```

Both providers should implement the same logical interface.

## Prompt Construction

Create a structured prompt containing:

```text
ROLE
TASK
JIRA CONTEXT
TEST CASE TEMPLATE
TESTING RULES
EXPECTED OUTPUT
```

The LLM must generate test cases based only on information available from the Jira issue and the supplied template.

Where information is missing, the model must not invent unsupported business requirements.

Clearly mark assumptions when necessary.

## Test Case Quality

Generated test cases should cover, where applicable:

* Positive scenarios
* Negative scenarios
* Boundary conditions
* Validation
* Functional behavior
* Error handling
* Security considerations
* Integration scenarios
* Business rules
* Regression-impacting scenarios

Do not generate irrelevant test cases merely to increase quantity.

## Output Requirements

The generated result must follow the selected template exactly.

Provide the result in a readable format such as:

```text
Test Case ID:
TC-001

Test Scenario:
Valid user login

Test Case Description:
Verify that an authorized user can log in successfully.

Preconditions:
...

Test Data:
...

Test Steps:
1. ...
2. ...
3. ...

Expected Result:
...

Priority:
High

Test Type:
Positive
```

Allow the user to copy or download the generated output.

## Security Requirements

Follow these rules:

* Never hard-code secrets.
* Never print Jira API tokens.
* Never print Groq API keys.
* Never commit `.env`.
* Provide `.env.example`.
* Mask secret fields in the UI.
* Use HTTPS for Jira URLs where applicable.
* Validate configuration before making API calls.
* Handle API errors without exposing sensitive implementation details.
* Do not send Jira credentials to the LLM.

Only Jira issue content required for test generation should be passed to the LLM.

## Error Handling

Every external dependency must have explicit error handling.

Provide user-friendly messages such as:

```text
Unable to connect to Jira.
Please verify the Jira URL and credentials in Settings.
```

```text
Ollama is unavailable.
Verify that Ollama is running or select Groq as the LLM provider.
```

```text
Jira issue PROJ-123 was not found or you do not have permission to access it.
```

Do not display raw stack traces to normal users.

Use logging for debugging while keeping credentials and sensitive data out of logs.

## UI Requirements

The UI should be:

* Clean
* Simple
* Modern
* Responsive
* Easy for QA engineers to understand
* ChatGPT-like on Page 1
* Configuration-oriented on Page 2

Suggested navigation:

```text
AI Test Assistant
Settings
```

Use Streamlit session state where appropriate.

The application should preserve the conversation during the current session.

# OUTPUT

Generate the complete implementation required to run the application.

Provide the following deliverables:

### 1. Application Source Code

Include all required Python files for:

* Streamlit frontend
* Jira integration
* Ollama integration
* Groq integration
* LLM provider manager
* Prompt builder
* Template loader
* Test case generator
* Configuration management
* Validation
* Error handling
* Logging

### 2. Template

Create:

```text
template/test_case_template.txt
```

with a professional QA test-case structure.

### 3. Dependency File

Create:

```text
requirements.txt
```

with only the necessary Python dependencies.

### 4. Environment Template

Create:

```text
.env.example
```

with placeholders only.

### 5. README

Provide complete setup instructions covering:

```text
Python installation
Virtual environment
Dependency installation
Ollama setup
Gemma 3 1B model configuration
Groq configuration
Jira configuration
Environment variables
Application startup
Troubleshooting
```

Example startup:

```bash
streamlit run app.py
```

### 6. Architecture Explanation

Briefly explain:

```text
UI
 ↓
Request Parser
 ↓
Jira Client
 ↓
Template Loader
 ↓
Prompt Builder
 ↓
LLM Manager
 ├── Ollama
 └── Groq
 ↓
Test Case Generator
 ↓
UI Output
```

### 7. Sample Usage

Show an end-to-end example using:

```text
Jira Issue: PROJ-123
Provider: Ollama
Model: gemma3:1b
Request: Create test cases for PROJ-123
```

# TONE

Use a **technical, precise, enterprise-quality, implementation-focused tone**.

Follow these rules:

* Do not make unnecessary architectural assumptions.
* Keep the application simple rather than over-engineering it.
* Prefer modular and maintainable code.
* Use clear class/function names.
* Use type hints where practical.
* Use environment variables for secrets.
* Do not hard-code credentials.
* Do not expose secrets in logs.
* Do not invent Jira data.
* Do not generate unsupported requirements.
* Avoid unnecessary dependencies.
* Avoid `Thread.sleep` or equivalent artificial delays.
* Do not create unnecessary database infrastructure unless required.
* Provide clean error handling.
* Make the code runnable with minimal modification.
* Clearly identify any configuration values the user must replace.
* Ensure Ollama is the primary local LLM and Groq is the optional fallback/alternative.
