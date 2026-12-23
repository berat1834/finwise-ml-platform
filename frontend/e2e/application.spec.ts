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
  payment_burden: { term: 36, bank_name: 'DenizBank', monthly_rate: 2.89, instalment: 5112.11, monthly_income: 9000, share: 0.568, level: 'high' },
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

const BATCH = {
  evaluated: 2, skipped: 1, errors: [{ line: 3, error: 'Yaş 18 ile 100 arasında olmalıdır.' }], threshold: 0.3, approved: 1, rejected: 1,
  average_risk: 0.5, approved_amount: 5000, accuracy: 1, bands: [{ band: '%0-10', count: 1, actual: 0 }, { band: '%50-100', count: 1, actual: 1 }],
  items: [
    { line: 4, age: 24, income: 35000, amount: 20000, risk: 0.91, approved: false, defaulted: true },
    { line: 2, age: 45, income: 90000, amount: 5000, risk: 0.04, approved: true, defaulted: false },
  ],
};

const OFFERS = {
  checked_at: '2026-12-20', stale: false,
  offers: [{
    bank_id: 'qnb', bank_name: 'QNB', url: 'https://www.qnb.com.tr/bireysel-ihtiyac-kredisi', condition: 'Yalnızca yeni müşteriler',
    monthly_interest_rate: 2.69, monthly_installment: 10346.57, processing_fee: 500, total_repayment: 124658.84, annual_cost_rate: 52,
  }],
  other_banks: [{ bank_id: 'akbank', bank_name: 'Akbank', url: 'https://www.akbank.com/basvurular/ihtiyac-kredi-basvurusu' }],
};

async function open(page: Page, role = 'analyst') {
  const sent: Record<string, unknown>[] = [];
  const bodies: Record<string, unknown> = {
    '/health': { status: 'up', uptime_seconds: 1 },
    '/auth/me': { username: 'ayse', role },
    '/api/dashboard-stats': { total_applications: 4, approval_rate: 75, total_volume: '$40,000', di_score: null },
    '/degerlendir': RESULT,
    '/customer/12345678901': { record_no: 42, defaulted: true, profile: { ...HISTORY.applications[0].form_data, person_age: 51 } },
    '/api/v2/applications/history': HISTORY,
    '/api/v2/data-mining/report': JSON.parse(readFileSync('../backend/data/mining_report.json', 'utf8')),
    '/auth/admin/users': { users: [
      { id: 1, username: 'ayse', email: 'a@x.co', role: 'admin', is_active: true, last_login: null, application_count: 2 },
      { id: 2, username: 'mehmet', email: 'm@x.co', role: 'analyst', is_active: true, last_login: null, application_count: 0 },
    ] },
    '/auth/admin/audit-log': { entries: [{ id: 1, event_type: 'auth_login_success', username: 'mehmet', application_id: null, created_at: '2026-01-02T10:00:00' }] },
    '/api/v2/batch-evaluate': BATCH,
    '/api/v2/bank-offers': OFFERS,
    '/api/v2/simulate/improvement-options': { suggestions: [], approval_paths: [
      { code: 'lower_loan', loan_amnt: 120000, risk: 0.21 }, { code: 'higher_income', person_income: 900000, risk: 0.24 },
    ] },
    '/api/v2/offers/fraud-stats': {
      total_applications: 20, blocked: 3, blocked_rate: 0.15, rules: [{ code: 'work_years', title: 'Çalışma süresi yaşa uymuyor', count: 3 }],
      recent: [{ application_id: 9, created_at: '2026-01-02T10:00:00', reasons: ['Çelişki açıklaması.'] }],
    },
    '/api/v2/ai-risk-assistant': { answer: 'Yanıt metni' },
    '/auth/sessions': { sessions: [
      { id: 1, current: true, device: 'Chrome, Windows', ip: '10.0.0.1', created_at: '2026-01-02T10:00:00', last_seen_at: '2026-01-02T10:05:00' },
      { id: 2, current: false, device: 'Safari, iPhone', ip: '10.0.0.2', created_at: '2026-01-01T09:00:00', last_seen_at: '2026-01-01T09:30:00' },
    ] },
    '/auth/2fa/setup': { secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/FinWise:ayse', qr: 'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22/%3E' },
    '/auth/2fa/enable': { recovery_codes: ['abcde-fghjk', 'mnpqr-stuvw'] },
    '/auth/change-username': { message: 'Kullanıcı adınız güncellendi', username: 'ayse.k', access_token: 'token2' },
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
  await page.getByLabel('İstenen kredi tutarı (TL)').fill('900000');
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

test('amounts can be entered in lira or dollars', async ({ page }) => {
  const sent = await open(page);
  await page.getByRole('button', { name: 'Orta riskli örnek' }).click();
  await expect(page.getByLabel('Yıllık gelir (TL)')).toHaveValue('532000');
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect.poll(() => sent.length).toBe(1);
  expect(sent[0]).toMatchObject({ currency: 'TRY', person_income: '532000', loan_amnt: '124000' });

  await expect(page.getByText('Bu bir döviz kuru değildir.')).toBeVisible();

  // Switching does not convert: a converted figure would look like a wrong exchange rate
  await page.getByText('Dolar ($)', { exact: true }).click();
  await expect(page.getByLabel('Yıllık gelir ($)')).toHaveValue('');
  await expect(page.getByText('yeniden yazın')).toBeVisible();
  await page.getByLabel('Yıllık gelir ($)').fill('30000');
  await page.getByLabel('İstenen kredi tutarı ($)').fill('7000');
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]).toMatchObject({ currency: 'USD', person_income: '30000', loan_amnt: '7000' });
});

test('an approved applicant compares banks and continues on the bank site', async ({ page }) => {
  await open(page);
  await page.route(/degerlendir$/, (route) => route.request().method() === 'OPTIONS'
    ? route.fulfill({ status: 204, headers })
    : route.fulfill({ headers, json: { ...RESULT, decision: 'Approved', red_olasiligi: 0.05, threshold: 0.3 } }));
  await page.getByRole('button', { name: 'Düşük riskli örnek' }).click();
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  const banks = page.getByRole('region', { name: 'Banka seçenekleri' });
  await expect(banks.getByLabel('Tutar (TL)')).toHaveValue('177000');
  await banks.getByRole('button', { name: 'Hesapla' }).click();
  await expect(banks.getByText('Ayda 10.347 TL')).toBeVisible();
  await expect(banks.getByRole('link', { name: /^QNB/ })).toHaveAttribute('href', 'https://www.qnb.com.tr/bireysel-ihtiyac-kredisi');
  await expect(banks.getByRole('link', { name: /^Akbank/ })).toBeVisible();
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
  await open(page, 'admin');
  await page.getByRole('navigation', { name: 'Mobil menü' }).getByRole('button', { name: 'Veri Madenciliği' }).click();
  for (const name of [/Örüntüleri bulma/, /Kural çıkarma/, /Birliktelik kuralları/, /Müşteri grupları/, /Yöntemleri karşılaştırma/, /Çapraz doğrulama/, /Modeli değerlendirme/, /Onay sınırını seçme/]) {
    await expect(page.getByRole('heading', { name })).toBeVisible();
  }
  const stat = (label: string) => page.locator('dl > div').filter({ hasText: label }).locator('dd');
  const before = await stat('Onaylanan kişi').textContent();
  await page.getByLabel(/^Onay sınırı/).press('ArrowRight');
  await expect(stat('Onaylanan kişi')).not.toHaveText(before ?? '');
  const tooWide = await page.evaluate(() => [...document.querySelectorAll('body *')]
    .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1 && !el.closest('.overflow-x-auto'))
    .map((el) => `${el.tagName}.${el.getAttribute('class')}`).slice(0, 5));
  expect(tooWide).toEqual([]);
});

test('only admins see the administration screen', async ({ page }) => {
  await open(page);
  await expect(page.getByText('ayse', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Yönetim' })).toHaveCount(0);
  for (const name of ['Veri Madenciliği', 'Model Sağlığı', 'Raporlar']) {
    await expect(page.getByRole('button', { name })).toHaveCount(0);
  }
  await expect(page.getByText('Gelir grupları arası eşitlik')).toHaveCount(0);

  await page.unrouteAll();
  await open(page, 'admin');
  await page.getByRole('button', { name: 'Yönetim' }).first().click();
  const users = page.getByRole('region', { name: 'Kullanıcılar' });
  await expect(users.getByRole('cell', { name: 'ayse (siz)' })).toBeVisible();
  // One account is the admin's own, so only the other one can be changed
  await expect(users.getByRole('button', { name: 'Hesabı kapat' })).toHaveCount(1);
  await expect(page.getByText('Giriş yaptı')).toBeVisible();
  for (const name of ['Veri Madenciliği', 'Model Sağlığı', 'Raporlar']) {
    await expect(page.getByRole('button', { name }).first()).toBeVisible();
  }
});

test('admin evaluates a file of applications', async ({ page }) => {
  await open(page, 'admin');
  await page.getByRole('button', { name: 'Yönetim' }).first().click();
  const batch = page.getByRole('region', { name: 'Toplu değerlendirme' });
  await batch.getByLabel('CSV dosyası seç').setInputFiles({ name: 'a.csv', mimeType: 'text/csv', buffer: Buffer.from('person_age\n45') });
  await expect(batch.getByRole('cell', { name: '%91' })).toBeVisible();
  await expect(batch.getByText('Satır 3: Yaş 18 ile 100 arasında olmalıdır.')).toBeVisible();
});

test('a refusal shows what would be approved', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Orta riskli örnek' }).click();
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  const paths = page.getByRole('region', { name: 'Onay almak için ne yapabilirsiniz?' });
  await expect(paths.getByText('120.000 TL')).toBeVisible();
  await expect(paths.getByText('900.000 TL')).toBeVisible();
});

test('admin sees the fraud statistics', async ({ page }) => {
  await open(page, 'admin');
  await page.getByRole('button', { name: 'Yönetim' }).first().click();
  const fraud = page.getByRole('region', { name: 'Dolandırıcılık (fraud) istatistikleri' });
  await expect(fraud.getByText('Toplam 20 başvurunun %15 kadarı')).toBeVisible();
  await expect(fraud.getByText('Çelişki açıklaması.')).toBeVisible();
});

test('a user changes their user name in the settings', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Ayarlar' }).first().click();
  const rename = page.getByRole('form', { name: 'Kullanıcı adını değiştir' });
  await rename.getByLabel('Yeni kullanıcı adı').fill('ayse.k');
  await rename.getByLabel('Mevcut şifreniz').fill('Sifre12345');
  await rename.getByRole('button', { name: 'Kullanıcı Adını Değiştir' }).click();
  await expect(page.getByText('Bundan sonra "ayse.k" ile giriş yapın.')).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('auth_token'))).toBe('token2');
});

test('a lira result shows the instalment burden', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Orta riskli örnek' }).click();
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  const burden = page.getByRole('region', { name: 'Taksit yükü' });
  await expect(burden.getByText('5.112 TL')).toBeVisible();
  await expect(burden.getByText(/Yüksek: taksit gelirinizin yarısından fazlası/)).toBeVisible();
});

test('settings offer the privacy rights', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Ayarlar' }).first().click();
  const privacy = page.getByRole('region', { name: 'Kişisel verilerim' });
  await expect(privacy.getByRole('button', { name: 'Verilerimi indir' })).toBeVisible();
  await expect(privacy.getByRole('button', { name: 'Hesabımı kalıcı olarak sil' })).toBeDisabled();
});

test('settings turn on two-step verification and list open sessions', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Ayarlar' }).first().click();
  const sessions = page.getByRole('region', { name: 'Açık oturumlar' });
  await expect(sessions.getByText('Bu cihaz')).toBeVisible();
  await expect(sessions.getByRole('button', { name: 'Oturumu kapat' })).toHaveCount(1);

  const tfa = page.getByRole('region', { name: 'İki adımlı doğrulama' });
  await tfa.getByLabel('Mevcut şifreniz').fill('Sifre12345');
  await tfa.getByRole('button', { name: 'Kurulumu başlat' }).click();
  await expect(tfa.getByText('JBSW Y3DP EHPK 3PXP')).toBeVisible();
  await tfa.getByLabel('Uygulamadaki 6 haneli kod').fill('123456');
  await tfa.getByRole('button', { name: 'Doğrula ve aç' }).click();
  await expect(tfa.getByText('abcde-fghjk')).toBeVisible();
  await expect(tfa.getByText('bir daha gösterilmeyecek')).toBeVisible();
});

test('a close result is marked as such', async ({ page }) => {
  await open(page);
  await page.route(/degerlendir$/, (route) => route.request().method() === 'OPTIONS'
    ? route.fulfill({ status: 204, headers })
    : route.fulfill({ headers, json: { ...RESULT, decision: 'Approved', red_olasiligi: 0.28, threshold: 0.3, borderline: true } }));
  await page.getByRole('button', { name: 'Orta riskli örnek' }).click();
  await page.getByRole('button', { name: 'Başvuruyu Değerlendir' }).click();
  await expect(page.getByRole('heading', { name: 'Sınırda: Uygun Bulundu' })).toBeVisible();
});

test('phone layout has a menu and no sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page);
  await expect(page.getByRole('heading', { name: 'Kredi Onay Durumunuzu Öğrenin' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('navigation', { name: 'Mobil menü' }).getByRole('button', { name: 'Ayarlar' }).click();
  await expect(page.getByRole('heading', { name: 'Ayarlar' }).first()).toBeVisible();
});
