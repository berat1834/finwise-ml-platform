import { readFileSync } from 'fs';
import { test, expect, Page } from '@playwright/test';

// The API is mocked, so these tests do not need a running backend.
const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' };

const RESULT = {
  application_id: 7, decision: 'Rejected', onay_olasiligi: 0.17, red_olasiligi: 0.83, threshold: 0.5,
  summary: 'Geri ödenmeme riski %83 olarak tahmin edildi.',
  reasons: [{ text: 'Geçmişte ödenmemiş bir borç kaydı var.', effect: 'olumsuz' }],
  adverse_action: { recommendations: ['Daha düşük bir tutar deneyin'] },
  shap_top_features: [{ feature: 'loan_percent_income', contribution: 0.7 }], explanation_method: 'heuristic',
};

const HISTORY = {
  applications: [{
    id: 3, applicant_name: 'Ayşe Yılmaz', decision: 'Approved', risk_score: 0.1, loan_amnt: 5000, created_at: '2026-01-02T10:00:00',
    form_data: {
      person_age: 30, person_income: 40000, person_emp_length: 0, person_home_ownership: 'RENT', loan_amnt: 5000,
      loan_int_rate: 9, loan_intent: 'MEDICAL', cb_person_cred_hist_length: 0, cb_person_default_on_file: 'N',
    },
  }],
};

async function open(page: Page) {
  const sent: Record<string, unknown>[] = [];
  const bodies: Record<string, unknown> = {
    '/health': { status: 'up', uptime_seconds: 1 },
    '/auth/me': { username: 'ayse', role: 'analyst' },
    '/api/dashboard-stats': { total_applications: 4, approval_rate: 75, total_volume: '$40,000', di_score: null },
    '/degerlendir': RESULT,
    '/customer/12345678901': { record_no: 42, defaulted: true, profile: { ...HISTORY.applications[0].form_data, person_age: 51 } },
    '/api/v2/applications/history': HISTORY,
    '/api/v2/data-mining/report': JSON.parse(readFileSync('../backend/data/mining_report.json', 'utf8')),
    '/api/v2/ai-risk-assistant': { answer: 'Yanıt metni' },
  };
  await page.route(/localhost:500\d\//, async (route) => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    const path = new URL(route.request().url()).pathname;
    if (path === '/degerlendir') sent.push(route.request().postDataJSON());
    return route.fulfill({ headers, json: bodies[path] ?? {} });
  });
  await page.addInitScript(() => localStorage.setItem('auth_token', 'token'));
  await page.goto('/');
  return sent;
}

test('empty form explains what is missing and sends nothing', async ({ page }) => {
  const sent = await open(page);
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByText('Yaş 18 ile 100 arasında olmalıdır.')).toBeVisible();
  await expect(page.getByLabel('Yaş')).toBeFocused();
  expect(sent).toHaveLength(0);
});

test('loan above yearly income is explained before sending', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Orta riskli örnek' }).click();
  await page.getByLabel('İstenen kredi tutarı ($)').fill('90000');
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByText('Kredi tutarı yıllık gelirden yüksek olamaz.')).toBeVisible();
});

test('result is shown in plain language and can be questioned', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Yüksek riskli örnek' }).click();
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByRole('heading', { name: 'Başvuru Uygun Bulunmadı' })).toBeVisible();
  await expect(page.getByText('Geçmişte ödenmemiş bir borç kaydı var.')).toBeVisible();
  await expect(page.getByText('Daha düşük bir tutar deneyin')).toBeVisible();
  await page.getByRole('button', { name: 'Soru Sor' }).click();
  await page.getByRole('button', { name: 'Neden bu karar verildi?' }).click();
  await expect(page.getByText('Yanıt metni')).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/SHAP|DTI|person_|loan_|Fraud/);
});

test('history keeps zero values and the user name survives a reload', async ({ page }) => {
  await open(page);
  await expect(page.getByText('ayse', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Başvuru Geçmişi' }).click();
  await page.getByRole('button', { name: /Ayşe Yılmaz/ }).click();
  await expect(page.getByLabel('Çalışma süresi (yıl)')).toHaveValue('0');
  await expect(page.getByLabel('Kredi geçmişi (yıl)')).toHaveValue('0');
  await expect(page.getByLabel('Ad soyad (isteğe bağlı)')).toHaveValue('Ayşe Yılmaz');
});

test('TCKN lookup fills the form and the real outcome is compared', async ({ page }) => {
  await open(page);
  await page.getByLabel('TC Kimlik No (TCKN)').fill('123');
  await page.getByRole('button', { name: 'Sorgula' }).click();
  await expect(page.getByText('11 haneli bir numara girin.')).toBeVisible();
  await page.getByLabel('TC Kimlik No (TCKN)').fill('12345678901');
  await page.getByRole('button', { name: 'Sorgula' }).click();
  await expect(page.getByLabel('Yaş')).toHaveValue('51');
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByText('Model doğru tahmin etti.')).toBeVisible();

  // An edited record no longer has a known outcome
  await page.getByLabel('Yaş').fill('30');
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByRole('heading', { name: 'Başvuru Uygun Bulunmadı' })).toBeVisible();
  await expect(page.getByText('Gerçekte ne oldu?')).toBeHidden();
});

test('data mining screen works on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page);
  await page.getByRole('navigation', { name: 'Mobil menü' }).getByRole('button', { name: 'Veri Madenciliği' }).click();
  for (const name of [/Örüntüleri bulma/, /Kural çıkarma/, /Müşteri grupları/, /Yöntemleri karşılaştırma/, /Modeli değerlendirme/]) {
    await expect(page.getByRole('heading', { name })).toBeVisible();
  }
  const tooWide = await page.evaluate(() => [...document.querySelectorAll('body *')]
    .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1 && !el.closest('.overflow-x-auto'))
    .map((el) => `${el.tagName}.${el.getAttribute('class')}`).slice(0, 5));
  expect(tooWide).toEqual([]);
});

test('phone layout has a menu and no sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page);
  await expect(page.getByRole('heading', { name: 'Kredi Başvurusu' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('navigation', { name: 'Mobil menü' }).getByRole('button', { name: 'Raporlar' }).click();
  await expect(page.getByRole('heading', { name: 'Raporlar' })).toBeVisible();
});
