import { test, expect } from '@playwright/test';
import { LoginPage } from '../pages/LoginPage';

const USERNAME = process.env.PLAYWRIGHT_USERNAME ?? '';
const PASSWORD = process.env.PLAYWRIGHT_PASSWORD ?? '';

test.describe('Salesforce Login - Invalid Credentials', () => {
  let loginPage: LoginPage;

  test.beforeEach(async ({ page }) => {
    loginPage = new LoginPage(page);
    await loginPage.goto();
  });

  test('login fails with wrong password', async ({ page }) => {
    test.skip(!USERNAME, 'PLAYWRIGHT_USERNAME env var not set');

    await loginPage.doLogin(USERNAME, 'WrongPassword123!');
    await expect(loginPage.errorMessage).toBeVisible();
    expect(await loginPage.getErrorMessage()).toContain('check your username and password');
  });

  test('login fails with empty username', async () => {
    await loginPage.enterPassword(PASSWORD);
    await loginPage.clickLogin();
    await expect(loginPage.errorMessage).toBeVisible();
  });

  test('login fails with empty password', async () => {
    await loginPage.enterUsername('invalid@example.com');
    await loginPage.clickLogin();
    await expect(loginPage.errorMessage).toBeVisible();
  });

  test('login fails with both fields empty', async () => {
    await loginPage.clickLogin();
    await expect(loginPage.errorMessage).toBeVisible();
  });

  test('login fails with invalid email format', async () => {
    await loginPage.enterUsername('not-an-email');
    await loginPage.enterPassword('Password123!');
    await loginPage.clickLogin();
    await expect(loginPage.errorMessage).toBeVisible();
  });
});
