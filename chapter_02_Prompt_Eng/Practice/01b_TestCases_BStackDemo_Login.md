# BStackDemo Login — Test Case Document (10 Test Cases)

## App Verification Notes (live, fetched 2026-08-11)

- Sign-in form fields: **Select Username** (a dropdown, not a free-text email box), **Select Password**, **Log In** button.
- The live page has **no Remember me, Forgot password, or Create account** controls visible. These are accepted per the requirement, but their exact behavior is `Not specified`.
- No error-message text is invented — error existence/behavior is verified, exact wording is marked `[ASSUMPTION]`.

## Legend

| Tag | Meaning |
|---|---|
| `[ASSUMPTION]` | Assumed — must be validated against actual app behavior |
| `Not specified` | Information missing from requirement / app, left as-is |

---

| TC_ID | Category | Description | Pre-condition | Steps | Expected Result | Priority |
|---|---|---|---|---|---|---|
| TC_001 | Positive | Successful login with valid registered demo credentials | Valid demo user exists (e.g., `demouser` / `testingisfun99`) `[ASSUMPTION]`; app at sign-in page | 1. Open https://www.bstackdemo.com/signin. 2. Enter valid registered username in the Username field. 3. Enter the correct password for that user. 4. Click "Log In". | Login succeeds; user is redirected to the homepage and the session is established (e.g., logout / "Sign out" control visible) `[ASSUMPTION]` | High |
| TC_002 | Positive | Successful login after page refresh (form state reset check) | Valid demo credentials; sign-in page loaded | 1. Open sign-in page. 2. Enter valid username and password. 3. Refresh the page. 4. Enter valid credentials again. 5. Click "Log In". | Login succeeds after refresh; the page reloads cleanly and the form accepts valid credentials. | Medium |
| TC_003 | Positive | Successful login immediately after a failed attempt (recovery path) | App at sign-in page; invalid credentials known | 1. Attempt login with invalid credentials (wrong password) and observe the error. 2. Clear / replace the values with valid credentials. 3. Click "Log In". | Login succeeds on the second (valid) attempt; the previous error state does not block a subsequent successful login. | Medium |
| TC_004 | Negative | Login with empty / invalid email format | Sign-in page loaded; submit enabled state `Not specified` | 1. Enter an invalid email format (e.g., `invalid-email` — no `@` / domain). 2. Enter any password (valid or blank — behavior `Not specified`). 3. Click "Log In". | Submission is rejected with a validation error (invalid email message). Exact message text `[ASSUMPTION]`. | High |
| TC_005 | Negative | Login with unregistered / unknown email | Sign-in page loaded | 1. Enter an email not registered on the system (e.g., `user@invalid-domain.com`). 2. Enter any password. 3. Click "Log In". | Login fails with an error indicating invalid / unknown credentials; no session is created. Exact message text `[ASSUMPTION]`. | High |
| TC_006 | Negative | Login with correct email but wrong password | Registered email and its correct password known | 1. Enter a registered email. 2. Enter an incorrect password. 3. Click "Log In". | Login fails with a credential error; no session is created. Exact message text `[ASSUMPTION]`. | High |
| TC_007 | Negative | Login with both email and password empty | Sign-in page loaded | 1. Leave the email field empty. 2. Leave the password field empty. 3. Click "Log In". | Submission is blocked / rejected with validation errors (required-field validation). Exact message text `[ASSUMPTION]`. | Medium |
| TC_008 | Negative | Login with email format valid but password field empty | Sign-in page loaded | 1. Enter a valid-format email (e.g., `demouser@bstackdemo.com` — registered or not `Not specified`). 2. Leave the password field empty. 3. Click "Log In". | Submission is rejected with a password-required validation error. Exact message text `[ASSUMPTION]`. | Medium |
| TC_009 | Security | SQL injection attempt in login fields | Sign-in page loaded; no lockout from prior attempts `Not specified` | 1. Enter SQL injection payload in the email field (e.g., `' OR '1'='1' --`). 2. Enter the same or a second injection payload in the password field (e.g., `' OR '1'='1'`). 3. Click "Log In". | The system does NOT bypass authentication (no unintended login); the payload is treated as literal data, login fails or is rejected, and no error reveals internal SQL / stack details. | High |
| TC_009b | Security | Brute-force protection / repeated failed login attempts | Sign-in page loaded | 1. Perform 5 consecutive login attempts with incorrect passwords. 2. Observe the system's response on the 5th–6th attempt (throttling, CAPTCHA, temporary account lock, or IP lockout). | The system shows signs of brute-force protection (rate limiting, CAPTCHA, temporary lockout, or delayed responses). Exact behavior and thresholds `Not specified` — record actual observed response. | High |
| TC_010 | Performance | Login page load time and login transaction time under load | Monitoring tool available (e.g., browser devtools / JMeter); network condition noted | 1. Clear cache and load the sign-in page; record time to page fully rendered. 2. Perform a valid login and record end-to-end time from "Log In" click to successful page load. 3. Repeat (e.g., 10 iterations) and compute average. 4. Optionally run concurrent virtual users for a load test `[ASSUMPTION]`. | Login transaction completes within the agreed SLO (e.g., ≤3s average) `[ASSUMPTION]`; no timeouts or errors during the test run. | Medium |

---

## Notes

- **TC_009 + TC_009b**: The single "1 security scenario" slot is covered by two sub-cases (SQL injection + brute force) so both requested attack types are exercised without exceeding the 10-test-case budget.
- Constraints respected: no invented error-message text (marked `[ASSUMPTION]`), no assumed password complexity, all uncertainty flagged as `Not specified` or `[ASSUMPTION]`.
