import { test, expect, Page } from '@playwright/test';

// The API is mocked, so these tests do not need a running backend.
const cors = {
  'access-control-allow-origin': '*',
  'access-control-allow-headers': '*',
  'access-control-allow-methods': '*',
};

async function mockApi(page: Page, routes: Record<string, { status?: number; body: unknown }>) {
  await page.route(/localhost:500\d\//, async (route) => {
    const path = new URL(route.request().url()).pathname;
    const match = routes[path];
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    return route.fulfill({ status: match?.status ?? 200, headers: cors, json: match?.body ?? {} });
  });
}

async function login(page: Page) {
  await page.getByLabel('Kullanıcı Adı').fill('analist');
  await page.getByLabel('Şifre').fill('Sifre12345');
  await page.getByRole('button', { name: 'Giriş Yap' }).click();
}

test.describe('Authentication', () => {
  test('shows the login form initially', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'Hesabınıza giriş yapın' })).toBeVisible();
    await expect(page.getByLabel('Kullanıcı Adı')).toBeVisible();
    await expect(page.getByLabel('Şifre')).toBeVisible();
  });

  test('shows a Turkish error on invalid login', async ({ page }) => {
    await mockApi(page, { '/auth/login': { status: 401, body: { error: 'Invalid credentials' } } });
    await page.goto('/');
    await login(page);
    await expect(page.getByText('Kullanıcı adı veya şifre hatalı.')).toBeVisible();
  });

  test('returns to the login form when the session is rejected', async ({ page }) => {
    await mockApi(page, {
      '/auth/login': { body: { access_token: 'token', username: 'analist', role: 'analyst' } },
      '/health': { body: { status: 'up', uptime_seconds: 1 } },
      '/api/dashboard-stats': { body: { total_applications: 0, approval_rate: 0, total_volume: '₺0', di_score: null } },
      '/api/v2/applications/history': { status: 401, body: { error: 'Token expired' } },
    });
    await page.goto('/');
    await login(page);
    await page.getByRole('button', { name: 'Başvuru Geçmişi' }).click();
    await expect(page.getByRole('heading', { name: 'Hesabınıza giriş yapın' })).toBeVisible();
  });
});
