# RICEPOT Prompt – 10 VWO Login Test Cases (TestRail Import Format)

## RICEPOT Prompt (as specified)

**ROLE:** Act as a Senior QA Engineer experienced in web application testing and test-case design.

**Instructions:** Create 10 important test cases for the VWO Login Page. Include a balanced combination of positive, negative, and important/critical feature scenarios.

**CONTEXT:** Application: VWO Login Page | URL: https://app.vwo.com/#/login | The login page allows registered users to authenticate and access the VWO application.

**EXPECTED:** The 10 test cases should cover important areas such as: Valid login; Invalid username/email; Invalid password; Blank username/email; Blank password; Both fields blank; Password field masking; Login button validation; Error-message validation; Forgot Password / important authentication feature. Include both positive and negative scenarios, with priority assigned to each test case.

**PARAMETERS:** Total test cases: 10. Positive: 3–4. Negative: 4–5. Important/Critical features: 2–3. Prioritize security and business-critical scenarios. Do not invent functionality; mark unverified features as `To Be Verified`. Keep test cases concise and practical.

**OUTPUT:** Generate the test cases in this format: `TC ID | Test Scenario | Test Type | Priority | Preconditions | Test Steps | Test Data | Expected Result`. Use priorities: Critical, High, Medium.

**TONE:** Professional, concise, clear, and suitable for an industry-level QA test-case document. Focus only on the 10 most important test cases and avoid unnecessary scenarios.

---

## Verification Notes (before test-case design)

- `app.vwo.com` is a client-rendered SPA; live fetch returned only a loading screen, so login-form behavior was NOT directly observed.
- Public references confirm the login page contains: **Username/Email field, Password field, Login button, "Forgot Password?" link**.
- **No public/demo credentials exist** for the application — valid test accounts are marked `To Be Verified`.
- Exact error-message text, forgot-password flow destination, and client-side validation behavior are marked `To Be Verified`. Nothing is invented.

---

## TestRail CSV Import Mapping

This document uses the **standard TestRail CSV-import column set**. The numeric fields map to TestRail's built-in IDs as follows:

| Field | TestRail ID Mapping |
|---|---|
| **Template** | `1` = Test Case (Text) |
| **Type** | `4` = Functional, `5` = Negative, `7` = Security, `9` = Usability |
| **Priority** | `2` = Medium, `3` = High, `4` = Critical |
| **Automation Type** | `0` = None (manual — automation not yet implemented) |

In the **Steps** column, each step is written as `1. <action>` followed by its own `Expected Result:` line (TestRail's step format). Test data is embedded in the relevant steps and preconditions.

---

# VWO LOGIN PAGE — 10 TEST CASES (v1.0, TestRail Import)

| Case ID | Title | Section | Template | Type | Priority | Estimate | References | Automation Type | Preconditions | Steps |
|---|---|---|---|---|---|---|---|---|---|---|
| TC_01 | Login with valid registered credentials | VWO Login > Positive | 1 - Test Case (Text) | 4 - Functional | 4 - Critical | 5m | — | 0 - None | 1. VWO login page is accessible (https://app.vwo.com/#/login). 2. Valid registered test account available (`To Be Verified`). | 1. Open the login URL in a supported browser.<br>Expected Result: Login page loads; Username/Email, Password, Login button, and "Forgot Password?" link are present.<br>2. Enter the registered username/email (e.g. `qa.login.001@testdata.local`) in the Username/Email field.<br>Expected Result: Value is accepted into the field.<br>3. Enter the correct password for the account in the Password field.<br>Expected Result: Characters are masked; value is accepted.<br>4. Click the **Login** button.<br>Expected Result: User is authenticated and redirected to the VWO dashboard; a valid session is created; no error message is displayed. |
| TC_02 | Login with invalid/unregistered username or email | VWO Login > Negative | 1 - Test Case (Text) | 5 - Negative | 4 - Critical | 5m | — | 0 - None | 1. Login page is accessible. 2. Password field can be populated with a well-formed value. | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Enter an unregistered/invalid email (`invalid.user@testdata.local`) in the Username/Email field.<br>Expected Result: Value is accepted into the field.<br>3. Enter a well-formed password (`Test@123`) in the Password field.<br>Expected Result: Characters are masked; value is accepted.<br>4. Click the **Login** button.<br>Expected Result: Login fails; an appropriate credential error message is displayed (exact text `To Be Verified`); no session is created and the dashboard is not accessible. |
| TC_03 | Login with valid email and incorrect password | VWO Login > Negative | 1 - Test Case (Text) | 5 - Negative | 4 - Critical | 5m | — | 0 - None | 1. Login page is accessible. 2. Valid registered account available (`To Be Verified`). | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Enter the registered email in the Username/Email field.<br>Expected Result: Value is accepted into the field.<br>3. Enter an incorrect password (`WrongPass@999`) in the Password field.<br>Expected Result: Characters are masked; value is accepted.<br>4. Click the **Login** button.<br>Expected Result: Login fails; a credential error message is displayed (exact text `To Be Verified`); no session is created; the user remains on the login page. |
| TC_04 | Login with blank Username/Email field | VWO Login > Negative | 1 - Test Case (Text) | 5 - Negative | 3 - High | 5m | — | 0 - None | 1. Login page is accessible. | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Leave the Username/Email field blank.<br>Expected Result: Field remains empty.<br>3. Enter a valid password (`Test@123`) in the Password field.<br>Expected Result: Characters are masked; value is accepted.<br>4. Click the **Login** button.<br>Expected Result: Login is blocked; a required-field validation message is displayed for the Username/Email field (client-side validation behavior `To Be Verified`); no request is submitted with empty values. |
| TC_05 | Login with blank Password field | VWO Login > Negative | 1 - Test Case (Text) | 5 - Negative | 3 - High | 5m | — | 0 - None | 1. Login page is accessible. 2. Valid registered account available (`To Be Verified`). | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Enter the registered email in the Username/Email field.<br>Expected Result: Value is accepted into the field.<br>3. Leave the Password field blank.<br>Expected Result: Field remains empty.<br>4. Click the **Login** button.<br>Expected Result: Login is blocked; a required-field validation message is displayed for the Password field (client-side validation behavior `To Be Verified`); no authentication request is submitted. |
| TC_06 | Login with both Username/Email and Password blank | VWO Login > Negative | 1 - Test Case (Text) | 5 - Negative | 3 - High | 5m | — | 0 - None | 1. Login page is accessible. | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Leave both the Username/Email and Password fields blank.<br>Expected Result: Both fields remain empty.<br>3. Click the **Login** button.<br>Expected Result: Login is blocked; validation messages are displayed for both fields (client-side validation behavior `To Be Verified`); no authentication request is submitted. |
| TC_07 | Password field masking (no plaintext display) | VWO Login > Positive | 1 - Test Case (Text) | 7 - Security | 3 - High | 10m | — | 0 - None | 1. Login page is accessible. 2. Browser DevTools available for DOM inspection. | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Enter a password (`Secret@Vwo#2026`) in the Password field.<br>Expected Result: Typed characters are displayed as masked dots/bullets, not plaintext.<br>3. Inspect the Password field's `type` attribute in DevTools.<br>Expected Result: `type="password"`; no plaintext is visible in the UI or DOM (network visibility of credentials `To Be Verified`). |
| TC_08 | Login button validation (presence, enabled state, Enter-key submission) | VWO Login > Positive | 1 - Test Case (Text) | 4 - Functional | 2 - Medium | 5m | — | 0 - None | 1. Login page is accessible. | 1. Open the login URL.<br>Expected Result: Login page loads; the **Login** button is displayed and enabled (enabled/disabled state on empty fields `To Be Verified`).<br>2. Enter valid credentials (registered email + correct password) in both fields.<br>Expected Result: Values are accepted into the fields.<br>3. Press the **Enter** key instead of clicking the button.<br>Expected Result: The form submits; the user is authenticated and redirected to the VWO dashboard. |
| TC_09 | Error-message validation on failed login | VWO Login > Critical Features | 1 - Test Case (Text) | 4 - Functional | 3 - High | 10m | — | 0 - None | 1. Login page is accessible. 2. Valid registered account available (`To Be Verified`). | 1. Open the login URL.<br>Expected Result: Login page loads.<br>2. Enter invalid credentials (unregistered email + wrong password) and click **Login**.<br>Expected Result: A clear, non-technical error message is displayed (exact text `To Be Verified`); no stack traces, SQL details, or sensitive information are leaked.<br>3. Re-enter valid credentials (registered email + correct password) and submit again.<br>Expected Result: Login succeeds and the error message clears after the next submission. |
| TC_10 | "Forgot Password?" link — password recovery flow | VWO Login > Critical Features | 1 - Test Case (Text) | 4 - Functional | 3 - High | 10m | — | 0 - None | 1. Login page is accessible. 2. Valid registered test account available (`To Be Verified`). | 1. Open the login URL.<br>Expected Result: Login page loads; the **Forgot Password?** link is present and clickable.<br>2. Click the **Forgot Password?** link.<br>Expected Result: User is taken to the password-recovery flow (destination `To Be Verified`).<br>3. Enter the registered email and submit.<br>Expected Result: An appropriate confirmation/instruction message is displayed (exact behavior `To Be Verified`); no sensitive data is disclosed. |

---

## Test Case Summary

| Category | TC IDs | Count |
|---|---|---|
| **Positive** | TC_01, TC_07, TC_08 | 3 |
| **Negative** | TC_02, TC_03, TC_04, TC_05, TC_06 | 5 |
| **Important / Critical Feature** | TC_09, TC_10 | 2 |

| Priority | TC IDs | Count |
|---|---|---|
| **Critical (4)** | TC_01, TC_02, TC_03 | 3 |
| **High (3)** | TC_04, TC_05, TC_06, TC_07, TC_09, TC_10 | 6 |
| **Medium (2)** | TC_08 | 1 |
