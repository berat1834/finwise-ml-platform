# FinWise: Kredi Onay ve Risk Tahmini

Bankadan kredi almak isteyen kişinin, başvurmadan önce onay şansını ve geri ödememe riskini
görmesini sağlayan bir veri madenciliği projesi. Kişi bilgilerini TL veya dolar olarak girer;
sistem riski, bu riskin nedenlerini ve reddedilirse onay için neyin değişmesi gerektiğini gösterir.

[![Tests](https://github.com/berat1834/finwise-ml-platform/actions/workflows/tests.yml/badge.svg)](https://github.com/berat1834/finwise-ml-platform/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![XGBoost](https://img.shields.io/badge/Model-XGBoost-189FDD)](https://xgboost.ai/)
[![Flask](https://img.shields.io/badge/API-Flask-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Next.js](https://img.shields.io/badge/Aray%C3%BCz-Next.js-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Başvuru formu](docs/screenshots/application-form.png)

> **Yasal uyarı:** Bu proje yalnızca eğitim ve araştırma amaçlıdır. Gerçek kredi kararları için
> kullanılamaz. Kullanılan veri seti simüledir ve gerçek kişilere ait bilgi içermez.
>
> *This project is for educational and research purposes only and must not be used for real credit
> decisions. The dataset is simulated and contains no personal data.*

---

## Ne yapıyor?

| Kredi arayan kişi | Banka çalışanı (yönetici, kredi yöneticisi) |
| :--- | :--- |
| Aydınlatma metnini onaylayarak kayıt olur; kullanıcı adını ve şifresini değiştirir | Tüm başvuruları görür, sınırdaki kararları inceler, gerekçe yazarak değiştirir |
| Başvuruyu TL veya dolar olarak girer | **Veri Madenciliği** ekranında analizlerin tamamını inceler |
| Riskini, nedenlerini (SHAP), onay sınırına göre sonucu ve TL kredide taksit yükünü görür | Modelin zamanla bozulup bozulmadığını izler (Model Sağlığı) |
| Reddedilirse onay için gereken tutarı veya geliri görür | Raporları Excel için indirir, CSV dosyasıyla toplu değerlendirme yapar |
| Onaylanırsa bankaların yayımladığı oranlarla taksitleri karşılaştırır | Kullanıcıları yönetir, işlem kayıtlarını ve tutarsız başvuru istatistiklerini görür |
| Geçmiş başvurularını ve PDF raporunu görür, soru-cevap asistanına sorar | |
| Verilerini indirir, hesabını ve başvurularını siler (KVKK) | |

Normal kullanıcı yalnızca kendi başvurularını görür; banka ekranlarına erişimi sunucu tarafında da engellidir.

![Sonuç ve onay yolu](docs/screenshots/result.png)

---

## Veri madenciliği adımları

Tüm sayılar `backend/build_mining_report.py` tarafından veri setinden ve kullanılan modelden
hesaplanır ve uygulamadaki **Veri Madenciliği** ekranında gösterilir.

| # | Adım | Yöntem | Öne çıkan sonuç |
| :--- | :--- | :--- | :--- |
| 1 | Veriyi tanıma | Veri keşfi | 32.581 kayıt, 12 sütun, %21,8'i kredisini ödememiş |
| 2 | Veriyi hazırlama | Ön işleme | 165 tekrar ve 15 hatalı kayıt silindi, 2 sızıntı sütunu çıkarıldı, 3 sütun türetildi |
| 3 | Örüntüleri bulma | Keşifsel analiz | Kredi gelirin %30'unu geçince ödememe %22'den %69'a çıkıyor |
| 4 | Kural çıkarma | Karar ağacı | Gelirinin %31'inden fazlasını isteyen kiracıların %100'ü ödememiş (2.339 kişi) |
| 5 | Birliktelik kuralları | Apriori | "kirada + kredi/gelir %30 üstü" → ödememe; güven %100, lift 4,6 |
| 6 | Müşteri grupları | K-Means | 5 grup; en riskli grup düşük gelirli gençler (%44) |
| 7 | Yöntemleri karşılaştırma | Sınıflandırma + 5 katlı çapraz doğrulama | XGBoost en yüksek ROC-AUC |
| 8 | Modeli değerlendirme | Karışıklık matrisi, ROC, kalibrasyon, permütasyon önemi | 6.481 test kaydında %88,7 doğru |
| 9 | Onay sınırını seçme | Maliyet analizi | Sınır %30, doğrulama verisinde F1'e göre seçildi |

Apriori algoritması yeni bir kütüphane yerine `backend/app/services/apriori.py` içinde, her adımı
okunabilecek şekilde yazılmıştır.

![Veri Madenciliği ekranında Apriori sonuçları](docs/screenshots/data-mining.png)

---

## Model performansı

**Test verisi** (eğitimde hiç kullanılmayan 6.481 kayıt, onay sınırı %30):

| Ölçüt | Değer |
| :--- | :--- |
| Doğruluk | %88,7 |
| ROC-AUC | 0,912 |
| Kesinlik (reddedilenler) | %76,3 |
| Yakalama (reddedilenler) | %70,5 |
| Brier skoru (yüzdelerin gerçeğe yakınlığı, 0 kusursuz) | 0,079 |
| Gelir grupları arası eşitlik (en düşük / en yüksek gelir dilimi onay oranı) | 0,59 (%80 kuralını **geçmiyor**) |
| Ev durumu eşitliği (en düşük / en yüksek onay oranı) | 0,74 (%80 kuralını **geçmiyor**) |

**5 katlı çapraz doğrulama** (eğitim ve doğrulama kayıtları, 25.920 kayıt; test kayıtlarına dokunulmadı):

| Yöntem | ROC-AUC | F1 | Yakalama | Doğruluk |
| :--- | :--- | :--- | :--- | :--- |
| Lojistik regresyon | 0,803 ± 0,006 | 0,517 ± 0,011 | %39,8 ± 1,6 | %83,7 ± 0,3 |
| Karar ağacı | 0,831 ± 0,005 | 0,622 ± 0,011 | %46,4 ± 1,3 | %87,6 ± 0,4 |
| Random Forest | 0,867 ± 0,003 | 0,663 ± 0,015 | %52,6 ± 1,7 | %88,3 ± 0,4 |
| **XGBoost (kullanılan)** | **0,904 ± 0,004** | **0,716 ± 0,010** | **%68,9 ± 1,2** | %88,0 ± 0,4 |
| Herkese onay ver (karşılaştırma ölçütü) | 0,500 | 0,000 | %0,0 | %78,1 |

- XGBoost ayırma gücünde (ROC-AUC), F1'de ve riskli kişiyi yakalamada en iyisi. Doğrulukta Random
  Forest çok az önde. Veri dengesiz olduğu için doğruluk tek başına yanıltıcıdır: herkese onay
  vermek bile %78 doğru olur ama hiçbir riskli kişiyi yakalamaz.
- Gelir eşitliğini zorlayan bir Random Forest da denendi: eşitlik 0,84'e çıktı, ROC-AUC 0,72'ye
  düştü. Uygulamada risk yüzdeleri gerçekle uyuşan model kullanılıyor; bedeli bu eşitsizlik.
- Model `backend/production_model.joblib` olarak repoda hazır gelir. Yeniden eğitmek ve raporu
  yenilemek için: `make train-model`.

---

## Veri seti

`backend/credit_risk_dataset.csv`, Kaggle'daki
[Credit Risk Dataset](https://www.kaggle.com/datasets/laotse/credit-risk-dataset) dosyasıdır
(32.581 kayıt, 12 sütun) ve değiştirilmeden saklanır. Yayımlayan kişiye göre veri simüledir.
Temizlik adımları her eğitimde bellekte uygulanır:

1. Birebir tekrar eden 165 satır silinir; 15 hatalı kayıt çıkarılır (yaş 100 üstü, çalışma süresi 60 yıl üstü veya gelir 1.000.000 $ üstü).
2. Karar verildikten sonra belli olan `loan_grade` ve `loan_int_rate` kullanılmaz (veri sızıntısı).
3. `age_group`, `income_to_loan_ratio` ve `emp_stability` türetilir.
4. Boş çalışma süreleri (895 kayıt) ortanca ile doldurulur, sayılar ölçeklenir, kategoriler sütunlara açılır.
5. Kayıtlar %64 eğitim, %16 doğrulama, %20 test olarak bölünür.

## TL ve dolar

Model, ABD'de dolarla yaşayan insanların verisiyle eğitildi. TL tutarlar **döviz kuruyla değil,
alım gücüyle** çevrilir (Dünya Bankası `PA.NUS.PRVT.PP`, Türkiye 2025: 1 $ ≈ 17,74 TL). Kur
kullanılsaydı sıradan bir maaş modele aşırı yoksulluk gibi görünürdü. Bu bir yaklaşımdır:
Türkiye'den gerçek kredi verisiyle doğrulanmamıştır. Değer `backend/app/services/currency.py` ve
`frontend/src/lib/currency.ts` içindedir; yılda bir güncellenmelidir.

## Taksit yükü

Model faizi görmez (veri sızıntısı olduğu için çıkarıldı). Türkiye'deki yüksek faizle bu önemli bir
eksik olduğu için TL başvurularda modelin yanında ayrı bir kural çalışır: yayımlanan en düşük oranla
ve yasal en uzun vadeyle aylık taksit hesaplanır ve aylık gelirle karşılaştırılır. Gelirin %30'una
kadarı uygun, %50'ye kadarı dikkat, üstü yüksek sayılır. Bu sınırlar yaygın bankacılık
uygulamasından alınmıştır, yasal bir sınır değildir; diğer borçlar hesaba katılmaz. Kural sonucu
değiştirmez, yalnızca uyarır (`backend/app/services/bank_rates.py`, `payment_burden`).

## Kişisel veriler (KVKK)

- Kayıt sırasında **Aydınlatma Metni** gösterilir ve okunduğu onaylanır; hangi sürümün ne zaman
  onaylandığı kaydedilir. Veriler hizmetin sunulması için işlendiğinden ayrıca açık rıza istenmez.
- **Ayarlar** sayfasında kişi verilerini JSON olarak indirebilir ve hesabını silebilir. Silmede
  başvurular silinir; güvenlik kayıtları kişiyi gösteren bilgiler çıkarılarak saklanır.
- Banka çalışanı hesapları kararların kaydı bozulmasın diye kendini silemez; hesabı yönetici kapatır.
- Metin `frontend/src/components/PrivacyNotice.tsx` içindedir. Bir eğitim projesi için
  hazırlanmıştır, hukuki danışmanlık yerine geçmez; kullanmadan önce veri sorumlusu bilgisini doldurun.

## Banka oranları

`backend/data/bank_rates.json` yalnızca bankaların kendi sitelerinde yayımladığı oranları, koşulunu,
bağlantısını ve kontrol tarihini içerir. Taksitler KKDF ve BSMV dahil hesaplanır. Oranlar
kendiliğinden güncellenmez; 30 günden eskiyse ekranda uyarı çıkar. Başvuru bankanın kendi sitesinde yapılır.

---

## Teknik yapı

| Katman | Kullanılanlar |
| :--- | :--- |
| Makine öğrenmesi | XGBoost, scikit-learn, SHAP, fairlearn, pandas |
| API | Flask (Blueprint), SQLAlchemy, Alembic, JWT, Flask-Limiter, Swagger (`/apidocs`) |
| Veritabanı | Geliştirmede SQLite, üretimde PostgreSQL |
| Arayüz | Next.js 16, React 19, TypeScript, Tailwind CSS, Recharts |
| Test | pytest (arka uç), Playwright (tarayıcı), GitHub Actions |

```
backend/
├── app_v2_secure.py          # Flask uygulaması (tek giriş noktası)
├── start.py                  # Arka ucu başlatır
├── train_credit_model.py     # Modeli eğitir
├── build_mining_report.py    # Veri Madenciliği ekranının tüm sayılarını üretir
├── credit_risk_dataset.csv   # Kaggle veri seti (değiştirilmeden)
├── production_model.joblib   # Kullanılan model
├── app/services/             # Apriori, para birimi, banka oranları, PDF, toplu değerlendirme...
└── data/                     # Rapor, banka oranları, örnek müşteriler
frontend/
├── src/app/page.tsx          # Ana sayfa ve menü
├── src/components/           # Form, sonuç, onay yolu, banka seçenekleri, ekranlar
└── e2e/                      # Playwright testleri
tests/                        # pytest testleri
```

---

## Kurulum

Gerekenler: Python 3.12+ ve Node.js 20+. Komutlar Windows PowerShell içindir.

1. Projeyi indirin ve paketleri kurun:
   ```powershell
   git clone https://github.com/berat1834/finwise-ml-platform.git
   cd finwise-ml-platform
   python -m venv .venv
   .venv\Scripts\pip install -r backend\requirements.txt
   ```
2. `backend\.env.example` dosyasını `backend\.env` adıyla kopyalayın. `SECRET_KEY` ve `JWT_SECRET_KEY` için birer rastgele değer üretin,
   `DATABASE_URL` satırını `sqlite:///finwise_credit.db` yapın:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
3. Yönetici hesabını oluşturun. Şifre ekrana bir kez yazılır:
   ```powershell
   cd backend
   ..\.venv\Scripts\python seed_db.py
   cd ..
   ```
4. Arka ucu başlatın:
   ```powershell
   .venv\Scripts\python backend\start.py
   ```
5. Ayrı bir pencerede arayüzü başlatın (`frontend\.env.example` dosyasını önce `frontend\.env.local` adıyla kopyalayın):
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
6. Tarayıcıda `http://localhost:3000` adresini açın.

### Testler

```powershell
.venv\Scripts\python -m pytest              # arka uç
cd frontend; npm run lint; npx playwright test --project=chromium
```

---

## API kullanımı

Tüm istekler giriş belgesi (JWT) ister. Uç noktaların tam listesi arka uç çalışırken
`http://localhost:5000/apidocs` adresindedir.

```powershell
# 1. Giriş yapın, yanıttaki access_token değerini alın
curl -X POST http://localhost:5000/auth/login -H "Content-Type: application/json" `
  -d '{"username": "kullanici_adiniz", "password": "sifreniz"}'
```

```http
POST http://localhost:5000/degerlendir
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "currency": "TRY",
  "person_age": 30,
  "person_income": 600000,
  "person_emp_length": 5,
  "loan_amnt": 100000,
  "loan_int_rate": 10,
  "loan_grade": "B",
  "cb_person_cred_hist_length": 6,
  "person_home_ownership": "RENT",
  "loan_intent": "PERSONAL",
  "cb_person_default_on_file": "N"
}
```

`loan_int_rate` ve `loan_grade` zorunlu alanlardır ama model kullanmaz (veri sızıntısı). Yanıtın bir kısmı:

```json
{
  "decision": "Approved",
  "red_olasiligi": 0.1837,
  "threshold": 0.3,
  "borderline": false,
  "summary": "Geri ödenmeme riski %18 olarak tahmin edildi. %30 sınırının altında olduğu için başvuru uygun bulundu.",
  "reasons": [{ "text": "İstenen kredi, yıllık gelirin %17 kadarı. Bu oran makul.", "effect": "olumlu" }]
}
```

Reddedilen bir başvuru için onay yolu: `POST /api/v2/simulate/improvement-options` (`approval_paths` alanı).
Soru-cevap asistanı (`POST /api/v2/ai-risk-assistant`) kural tabanlıdır; dışarıdaki bir yapay zekâ servisine bağlanmaz.

---

## Sınırlar

- **Veri simüle:** Sonuçlar gerçek bir bankanın kararını temsil etmez.
- **TL sonucu yaklaşık:** Alım gücü çevirisi ortalama bir değerdir ve Türkiye verisiyle doğrulanmadı.
- **Model faizi görmez:** Türkiye'deki yüksek faizle taksit yükü daha ağırdır, bu yüzden risk olduğundan düşük görünebilir. TL başvurularda ayrı bir taksit yükü kuralı bunu uyarır ama modelin kendisi değişmez.
- **Tutarsız bilgi kontrolü kural tabanlı:** Veride dolandırıcılık etiketi olmadığı için iki tutarlılık kuralı kullanılır; bu bir kanıt değil, inceleme uyarısıdır.
- **TC kimlik sorgusu bir simülasyon:** Findeks'e bağlanmaz, veri setinden bir kayıt getirir.
- **Banka oranları elle güncellenir:** Doğrudan başvuru için bankalarla anlaşma gerekir.
- **E-posta doğrulama ve "şifremi unuttum" yok:** Bir e-posta servisi gerektirir. Şifresini unutan kişiye yönetici yeni şifre verebilir.

---

## Lisans ve geliştirici

MIT Lisansı, ayrıntılar için [LICENSE](LICENSE).

Berat, Veri Madenciliği dersi projesi, 2026.
