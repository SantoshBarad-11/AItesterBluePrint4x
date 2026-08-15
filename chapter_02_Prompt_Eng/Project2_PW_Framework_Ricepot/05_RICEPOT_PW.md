# RICEPOT Framework — Playwright Salesforce Login (POM)

## Role
You are a QA automation tester with 15 years of experience. You have a very good understanding of IT and CRM projects like [salesforce.com](https://salesforce.com/). You need to create a framework with Playwright, TypeScript, and the Page Object Model (POM) pattern, and it should be an enterprise-level framework that we need to create.

## I -> Instructions

- Generate a complete Playwright with TypeScript automation script following enterprise-level standards.
- Automate and verify the results of the login page [login.salesforce.com/?locale=in](https://login.salesforce.com/?locale=in), ensuring the UI is thoroughly tested with valid and invalid testcases.
- [Critical] - Apply Playwright test annotations and lifecycle hooks (`test`, `beforeEach`, `afterEach`) with necessary setup/teardown logic.
- [Critical] Implement robust exception handling within both the Page Object Model and test scripts using explicit try–catch blocks or Playwright's built-in wait/assertion retry mechanisms.
- [Mandatory] Use Page Object Model with constructor initialization and reusable action methods, including locators declared as class properties.
- [Mandatory] It is important that you use only robust, stable locators — prefer `getByRole`, `getByLabel`, and `data-testid` attributes; avoid brittle CSS chains.
- [Output] - Output only runnable code, no explanations, comments, dependencies, or extra text.
- [Don't] - Don't use flaky locators like nested CSS selectors, index-based `nth()`, or XPath derived from DOM position.
- [Don't] - Don't add comments, `page.waitForTimeout()`, and other bad coding practices.
- [Generate] - Generate the scripts only with the valid and invalid testcases of the login page.
- [Don't Use] `waitForTimeout()` anywhere; rely on Playwright's auto-waiting, `expect().toPass()`, and explicit waits.
- Maintain a consistent structure, readability, and modularity across all generated scripts.

## C -> Context
You are creating login page scripts with a proper framework for the Salesforce login, which is an AB Testing website with a valid and invalid login page. On the login page you have the email, password, and submit button with remember me functionality. Credentials must be read from environment variables, never hardcoded.

## E -> Example
Example structure for Page Object Model in Playwright:

```typescript
import { Page, Locator } from '@playwright/test';

export class LoginPage {
  readonly page: Page;
  readonly username: Locator;
  readonly password: Locator;
  readonly loginButton: Locator;

  constructor(page: Page) {
    this.page = page;
    this.username = page.getByLabel('Username');
    this.password = page.getByLabel('Password');
    this.loginButton = page.getByRole('button', { name: 'Log In' });
  }

  async doLogin(user: string, pass: string) {
    await this.username.fill(user);
    await this.password.fill(pass);
    await this.loginButton.click();
  }
}
```

## P -> PARAMETERS
Production-level automation script expert with pin-point accuracy and almost zero bad coding practice.

- I have external URLs and external staging URLs. I will give you the external username and password as well.
- Framework: Playwright + TypeScript, Page Object Model, run via `npx playwright test`.
- Locators: `getByRole` / `getByLabel` / `data-testid` only.
- Credentials: `PLAYWRIGHT_USERNAME` and `PLAYWRIGHT_PASSWORD` environment variables.
- Timeouts: 30 seconds per action.

## O -> Output
Provide only:

- 1 Page Object file
- 2 Playwright test scripts (valid and invalid login testcases)
- Playwright project configuration
- No explanations or additional content.

## T -> Tone
Technical, precise, enterprise-grade, code-only.
