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

  test('sign-up asks to confirm the privacy notice', async ({ page }) => {
    const sent: Record<string, unknown>[] = [];
    await mockApi(page, { '/auth/register': { status: 201, body: { message: 'ok', username: 'yeni.kisi' } }, '/auth/login': { status: 401, body: {} } });
    page.on('request', (r) => { if (r.url().endsWith('/auth/register') && r.method() === 'POST') sent.push(r.postDataJSON()); });
    await page.goto('/');
    await page.getByRole('button', { name: /Hesap oluştur|Kayıt ol/i }).first().click();
    await page.getByRole('button', { name: 'Kişisel Verilerin Korunması Aydınlatma Metni' }).click();
    await expect(page.getByRole('dialog', { name: 'Kişisel Verilerin Korunması Aydınlatma Metni' })).toBeVisible();
    await page.getByRole('dialog').getByRole('button', { name: 'Kapat' }).last().click();
    const form = page.getByRole('form', { name: 'Hesap oluşturma formu' });
    await form.getByLabel('Kullanıcı Adı').fill('yeni.kisi');
    await form.getByLabel('E-posta').fill('yeni@example.com');
    await form.getByLabel('Şifre', { exact: true }).fill('Sifre123456');
    await form.getByLabel('Şifre (Tekrar)').fill('Sifre123456');
    await form.getByLabel('Davet Kodu').fill('FW-1');
    await form.getByRole('button', { name: 'Hesap Oluştur' }).click();
    expect(sent).toHaveLength(0); // the box is not ticked yet
    await form.getByLabel(/okudum ve anladım/).check();
    await form.getByRole('button', { name: 'Hesap Oluştur' }).click();
    await expect.poll(() => sent.length).toBe(1);
    expect(sent[0]).toMatchObject({ username: 'yeni.kisi', privacy_notice_accepted: true });
  });

  test('two-step verification asks for the code after the password', async ({ page }) => {
    const codes: Record<string, unknown>[] = [];
    await mockApi(page, {
      '/auth/login': { body: { two_factor_required: true, challenge: 'abc' } },
      '/auth/login/2fa': { body: { access_token: 'token', username: 'analist', role: 'analyst' } },
      '/health': { body: { status: 'up', uptime_seconds: 1 } },
      '/auth/me': { body: { username: 'analist', role: 'analyst' } },
    });
    page.on('request', (r) => { if (r.url().endsWith('/auth/login/2fa') && r.method() === 'POST') codes.push(r.postDataJSON()); });
    await page.goto('/');
    await login(page);
    const step = page.getByRole('form', { name: 'İki adımlı doğrulama' });
    await expect(step.getByText('6 haneli kodu')).toBeVisible();
    await step.getByLabel('Doğrulama kodu').fill('123456');
    await step.getByRole('button', { name: 'Doğrula ve Giriş Yap' }).click();
    await expect(page.getByRole('heading', { name: 'Kredi Onay Durumunuzu Öğrenin' })).toBeVisible();
    expect(codes[0]).toEqual({ challenge: 'abc', code: '123456' });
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
