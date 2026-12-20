
# 📈 FinWise | AI-Driven Credit Risk Analysis & Scoring Engine

FinWise, finansal veri setleri üzerinden makine öğrenmesi algoritmalarını kullanarak kredi riskini ve müşteri skorlamasını tahmin eden, yüksek hassasiyetli bir mühendislik projesidir. **beratt.dev** ekosisteminin fintech odaklı amiral gemisi projesi olarak tasarlanmıştır.

## Platform Screenshots

![FinWise dashboard](docs/screenshots/dashboard.png)

![FinWise application form](docs/screenshots/application-form.png)

[![Tests](https://github.com/berat1834/finwise-ml-platform/actions/workflows/tests.yml/badge.svg)](https://github.com/berat1834/finwise-ml-platform/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Scikit-Learn](https://img.shields.io/badge/Scikit--Learn-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## ⚠️ Yasal Uyarı / Disclaimer

Bu proje **sadece eğitim ve araştırma amaçlı** paylaşılmıştır. Gerçek finansal kararlar, kredi başvuruları veya ticari uygulamalar için **kullanılamaz**. Proje kapsamında kullanılan tüm veri setleri anonimleştirilmiş, kamuya açık veya sentetiktir; **kişisel veri** veya gerçek müşteri bilgisi içermez. Proje, herhangi bir kurum veya kuruluşun ticari ürününü temsil etmez. Kullanımdan doğabilecek herhangi bir zarardan yazar(lar) sorumlu değildir.

This project is **for educational and research purposes only**. It must not be used for real financial decisions, credit applications, or commercial deployment. All datasets are anonymized, public, or synthetic; **no personal or customer data** is included. The project does not represent any commercial product. The author(s) are **not liable** for any damages arising from use.

Lisans: MIT — Ayrıntılar için LICENSE dosyasına bakınız.

---

## 🎯 Projenin Amacı

Geleneksel kredi değerlendirme süreçleri yavaş ve hata payı yüksek olabilmektedir. FinWise, geçmiş finansal verileri (gelir düzeyi, kredi geçmişi, demografik veriler vb.) analiz ederek bir müşterinin temerrüde düşme olasılığını saniyeler içinde tahmin eder.

### Temel Özellikler
- **Veri Ön İşleme (Preprocessing):** Kayıp verilerin doldurulması, aykırı değer analizi ve özellik ölçeklendirme.
- **Model Eğitimi:** Lojistik Regresyon, Random Forest ve XGBoost algoritmalarının karşılaştırmalı analizi.
- **Gerçek Zamanlı API:** Flask tabanlı REST API ile modelin diğer sistemlere entegrasyonu.
- **Performans Metrikleri:** Karmaşıklık Matrisi (Confusion Matrix), ROC-AUC eğrisi ve F1-Skoru üzerinden model validasyonu.

---

## 🔬 Matematiksel Temel

FinWise, temelinde olasılıksal bir sınıflandırma modeli kullanır. Modelimiz, bir müşterinin kredi riskini ($y=1$) tahmin etmek için şu lojistik fonksiyonu ($sigmoid$) baz alır:

$$P(y=1 | X) = \frac{1}{1 + e^{-(w^T X + b)}}$$

Burada $w$ ağırlık vektörünü, $X$ ise müşterinin finansal özelliklerini temsil eder. Model, maliyet fonksiyonunu (Log-Loss) minimize ederek en doğru tahmin parametrelerine ulaşır.

---

## 🚀 Teknik Stack

- **Dil:** Python 3.x
- **Kütüphaneler:** Pandas, NumPy, Scikit-learn, Matplotlib, Seaborn
- **API:** Flask (Deployment hazır)
- **Deployment:** [Vercel/Heroku/Docker - Tercihinize göre düzenleyin]

---

## 📊 Model Performansı

Eğitilen modelimiz test verisi üzerinde şu sonuçlara ulaşmıştır:

| Metrik | Değer |
| :--- | :--- |
| **Accuracy (Doğruluk)** | %88,7 |
| **ROC-AUC** | 0,912 |
| Precision (Reddedilen) | %76,3 |
| Recall (Reddedilen) | %70,5 |
| Brier skoru (yüzdelerin gerçeğe yakınlığı, 0 kusursuz) | 0,079 |
| Onay oranı, en düşük / en yüksek gelir dilimi | 0,59 (%80 kuralını **geçmiyor**) |
| Onay oranı, en düşük / en yüksek konut durumu | 0,74 (%80 kuralını **geçmiyor**) |

Değerler `backend/production_model.joblib` (XGBoost, onay sınırı %30) modelinin, eğitimde kullanılmayan 6.481
kayıtlık test ayrımındaki sonuçlarıdır. Önceki model gelir gruplarına daha eşit onay veriyordu (0,85), ancak verdiği
risk yüzdesi gerçek bir olasılık değildi: "%1 riskli" dediği kişilerin %11,6'sı kredisini ödememişti. Uygulamanın amacı
kişiye risk oranını göstermek olduğu için yüzdeleri gerçekle uyuşan model seçildi; bedeli bu eşitsizliktir.
Model repoda hazır gelir. Yeniden eğitmek için `make train-model` kullanın.

### Veri seti

`backend/credit_risk_dataset.csv`, Kaggle'daki "Credit Risk Dataset" dosyasıdır (32.581 kayıt, 12 sütun, 1,8 MB) ve
değiştirilmeden saklanır. Veri [Kaggle sayfasına](https://www.kaggle.com/datasets/laotse/credit-risk-dataset) göre simüledir, gerçek
müşterilere ait değildir. Aşağıdaki adımlar eğitim sırasında bellekte uygulanır:

1. Birebir tekrar eden 165 satır silinir; ardından 15 hatalı kayıt çıkarılır (yaş 100 üstü, çalışma süresi 60 yıl üstü veya gelir 1.000.000 $ üstü).
2. Karar verildikten sonra belli olan `loan_grade` ve `loan_int_rate` kullanılmaz (veri sızıntısı).
3. `age_group`, `income_to_loan_ratio` ve `emp_stability` türetilir.
4. Boş çalışma süreleri (895 kayıt) ortanca ile doldurulur, sayılar ölçeklenir, kategoriler sütunlara açılır.
5. Kayıtlar %64 eğitim, %16 doğrulama, %20 test olarak bölünür.

### TL ve dolar

Model dolar tutarlarla eğitildi. TL tutarlar döviz kuruyla değil, alım gücüyle çevrilir (Dünya Bankası
`PA.NUS.PRVT.PP`, Türkiye 2025: 17,74). Kur kullanılsaydı sıradan bir maaş modele aşırı yoksulluk gibi görünürdü. Bu bir
yaklaşımdır: Türkiye'den gerçek kredi verisiyle doğrulanmamıştır. Değer `backend/app/services/currency.py` ve
`frontend/src/lib/currency.ts` içindedir.

### Banka oranları

`backend/data/bank_rates.json` yalnızca bankaların kendi sitelerinde yayımladığı oranları, koşulunu, bağlantısını ve kontrol
tarihini içerir. Oranlar kendiliğinden güncellenmez; 30 günden eskiyse ekranda uyarı çıkar. Başvuru bankanın sitesinde yapılır.

> Aşağıdaki görseller önceki bir modele aittir, yukarıdaki tabloyla eşleşmez.

### Model Evaluation Visuals

![Model success metrics](docs/success_metrics.png)

![Confusion matrix](docs/confusion_matrix.png)

![Precision-recall curve](docs/precision_recall_curve.png)

![SHAP feature importance](docs/shap_summary_plot.png)

---

## ⚙️ Kurulum ve Kullanım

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
4. Backend'i başlatın:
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

### API Kullanımı

**Endpoint:** `POST http://localhost:5000/degerlendir`

**Request Body:**
```json
{
    "person_age": 30,
    "person_income": 50000,
    "person_emp_length": 5,
    "loan_amnt": 10000,
    "loan_int_rate": 7.5,
    "loan_percent_income": 0.2,
    "cb_person_cred_hist_length": 8,
    "person_home_ownership": "RENT",
    "loan_intent": "PERSONAL",
    "loan_grade": "B",
    "cb_person_default_on_file": "N"
}
```

**Response:**
```json
{
    "tahmin": "ONAYLANDI",
    "onay_olasiligi": 0.92,
    "red_olasiligi": 0.08
}
```

#### AI Risk Assistant (Yeni)

Risk analistleri için doğal dil açıklama endpoint'leri:

- `POST /api/v2/ai-risk-explanation`
- `POST /api/v2/fairness-summary`
- `POST /api/v2/ai-risk-assistant`

##### Hızlı Ortam Ayarı

`.env` dosyanıza aşağıdaki alanları ekleyin (veya `.env.example` kopyalayın):

```env
AI_ASSISTANT_PROVIDER=
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-3-5-sonnet-latest
```

Notlar:
- `AI_ASSISTANT_PROVIDER` boş bırakılırsa sistem deterministic (yerel) modda çalışır.
- `AI_ASSISTANT_PROVIDER=openai` veya `AI_ASSISTANT_PROVIDER=anthropic` seçilirse ilgili API key ile LLM modu aktif olur.

##### Örnek İstek (`/api/v2/ai-risk-assistant`)

```json
{
   "question": "Why was this loan rejected?",
   "application_id": 123,
   "fairness_context": {
      "disparate_impact_ratio": 0.79,
      "demographic_parity_difference": 0.09,
      "equal_opportunity_difference": 0.07
   }
}
```

---

## 📁 Dosya Yapısı

```
FinWise-ML Projem/
├── kredi_basvuru_sistemi.py        # Ana sistem (CLI)
├── app.py / app_v2_secure.py       # Flask web sunucusu
├── index.html / index_v2.html      # Web arayüzü
├── credit_risk_dataset.csv         # Eğitim verisi
├── model_fairness.joblib           # Eğitilmiş model
├── requirements.txt                # Gereken kütüphaneler
├── .env.example                    # Ortam değişkeni örneği
└── README.md                       # Bu dosya
```

---

## 🎯 Örnek Senaryolar

### Senaryo 1: Başarılı Başvuru
- **Yaş:** 35
- **Gelir:** $80,000
- **İş Deneyimi:** 10 yıl
- **Kredi Miktarı:** $15,000
- **Kredi Notu:** A
- **Sonuç:** ✅ ONAYLANDI (%95 olasılık)

### Senaryo 2: Riskli Başvuru
- **Yaş:** 22
- **Gelir:** $25,000
- **İş Deneyimi:** 1 yıl
- **Kredi Miktarı:** $30,000
- **Kredi Notu:** E
- **Geçmiş Temerrüt:** Evet
- **Sonuç:** ❌ REDDEDİLDİ (%78 olasılık)

---

## 🔧 Teknik Gereksinimler

- Python 3.9+
- 2GB RAM (minimum)
- İnternet bağlantısı (kurulum için)

---

## 🐛 Sorun Giderme

- Model Bulunamadı Hatası: `python kredi_basvuru_sistemi.py` ile modeli eğitin.
- Flask Kurulu Değil: `pip install flask flask-cors` komutunu çalıştırın.
- Grafik Görünmüyor: `pip install matplotlib seaborn` komutunu çalıştırın.
- Port Zaten Kullanımda: `app.py` dosyasında port numarasını değiştirin.

---

## 🔐 Güvenlik Notları

- Bu sistem demo amaçlıdır.
- Gerçek üretim ortamında ek güvenlik önlemleri alınmalıdır.
- Müşteri verileri şifrelenmeli ve güvenli saklanmalıdır.
- GDPR ve yerel veri koruma yasalarına uyulmalıdır.

---

## 📝 Lisans

MIT Lisansı — Ayrıntılar için LICENSE dosyasına bakınız.

---

## 👨‍💻 Geliştirici

Berat — Machine Learning Project

---

## 🤝 Katkıda Bulunma

1. Fork yapın
2. Feature branch oluşturun (`git checkout -b feature/yeniOzellik`)
3. Değişikliklerinizi commit edin (`git commit -am 'Yeni özellik eklendi'`)
4. Branch'inizi push edin (`git push origin feature/yeniOzellik`)
5. Pull Request oluşturun

---

## 📞 İletişim

Sorularınız için issue açabilirsiniz.

---

⭐ Projeyi beğendiyseniz yıldız vermeyi unutmayın!
