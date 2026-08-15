import { test, expect } from '@playwright/test';
import { LoginPage } from '../pages/LoginPage';

const USERNAME = process.env.PLAYWRIGHT_USERNAME ?? '';
const PASSWORD = process.env.PLAYWRIGHT_PASSWORD ?? '';

test.describe('Salesforce Login - Valid Credentials', () => {
  let loginPage: LoginPage;

  test.beforeEach(async ({ page }) => {
    loginPage = new LoginPage(page);
    await loginPage.goto();
  });

  test('login form renders with username, password and login button', async () => {
    await expect(loginPage.usernameInput).toBeVisible();
    await expect(loginPage.passwordInput).toBeVisible();
    await expect(loginPage.loginButton).toBeVisible();
  });

  test('login succeeds with valid credentials', async ({ page }) => {
    test.skip(!USERNAME || !PASSWORD, 'PLAYWRIGHT_USERNAME/PASSWORD env vars not set');

    await loginPage.doLogin(USERNAME, PASSWORD);

    await expect(page).toHaveURL(/my\.salesforce\.com/, { timeout: 30_000 });
  });

  test('remember me checkbox is checkable', async () => {
    await loginPage.checkRememberMe();
    await expect(loginPage.rememberMeCheckbox).toBeChecked();
    await loginPage.uncheckRememberMe();
    await expect(loginPage.rememberMeCheckbox).not.toBeChecked();
  });
});
