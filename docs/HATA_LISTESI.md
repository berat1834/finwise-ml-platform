# FinWise ML: Hata Listesi

Tarih: 2026-12-19 · Dal: `temiz-yukleme` · Commit: `5596d76`

**Kanıt sütunu**

- **Test:** Projenin ayrı bir kopyasında çalıştırılıp görüldü.
- **Kod:** Kod veya yapılandırma okunarak bulundu, çalıştırılmadı.

`app` kısaltması `backend/app_v2_secure.py` dosyasını gösterir.

---

## 1. Kritik

**Durum: K1-K10 kodda düzeltildi (2026-12-19).** Regresyon testleri: `tests/test_critical_regressions.py`. Tablo, düzeltme öncesi durumu anlatır.

K10'daki `testuser` ve `admin_test` hesapları `backend/instance/finwise_credit.db` içinden silindi. Kullanılmayan iki eski kopyada (`backend/` ve kök `instance/`) duruyorlar.

| # | Yer | Sorun | Öneri | Kanıt |
|---|---|---|---|---|
| K1 | `backend/.env`, `app:2593-2599` | Kullanılan `JWT_SECRET_KEY` ve `SECRET_KEY`, GitHub'daki kaynak kodda yazan varsayılan değerlerle aynı. Kodu gören ve sunucuya erişen herkes `admin` adına geçerli token üretebilir. Sunucu `0.0.0.0` üzerinde dinlediği için aynı ağdaki cihazlar da erişebilir. | İki anahtarı rastgele üretin, koddaki varsayılanları silin, geliştirmede `127.0.0.1` kullanın. | Test |
| K2 | `app:100-110` | `validate_config()` yorum satırında, hiç çağrılmıyor. Çağrılsa da K1'i yakalamaz: `...CHANGE-ME` arıyor, gerçek varsayılan `...CHANGE-ME-IN-PROD`. | `create_app` içinde çağırın, bilinen tüm varsayılanları reddedin. | Test |
| K3 | `backend/app/services/fraud_service.py:48-59` | Sahte "Açık Bankacılık" kuralı, yaş + gelir toplamından üretilen rastgele sayıyla temiz başvuruların yaklaşık %15'ini "gelir uyuşmazlığı" diye reddediyor (400 denemede %17). Arayüzdeki **Orta Risk** düğmesi bu yüzden her seferinde "REDDEDİLDİ (FRAUD)" veriyor. Kural pytest sırasında kapalı, testler göremiyor. | Kuralı kaldırın veya açıkça adlandırılmış bir demo bayrağına bağlayın. | Test |
| K4 | `app:1162` | Geçmiş silme rotasında `methods=["DELETE"]` yok. Bir **GET** isteği kaydı kalıcı siliyor, gerçek DELETE isteği ise 500 dönüyor. Eski arayüz (`index_v2.html`) DELETE kullandığı için tekil silme orada çalışmıyor. | `methods=["DELETE"]` ekleyin. | Test |
| K5 | `app:875-884` | `/simulate/approval` ve `/simulate/improvement-options` **her istekte 500** veriyor. `engineer_features()` çağrılmadığı için modelin beklediği üç sütun eksik. | `router.route` öncesinde `engineer_features` çağırın. | Test |
| K6 | `frontend/src/components/ScenarioSimulator.tsx:8-33` | Arayüzdeki simülatör modeli hiç çağırmıyor. Her müşteriye sabit +%15, +%8, +%12 gösteriyor. | K5'ten sonra gerçek uca bağlayın. | Kod |
| K7 | `app:630-669` | "SHAP" değerleri SHAP değil. Üretim modeli (`ExponentiatedGradient`) SHAP ile açıklanamıyor; hata `debug` seviyesinde gizlenip elle yazılmış sabit formül dönüyor. Grafik, PDF ve `/explain` bunu SHAP diye sunuyor. | Yanıta `method: "heuristic"` ekleyip etiketi düzeltin veya açıklanabilir bir yöntem kullanın. | Test |
| K8 | `app:2522-2536` | `/admin/reload-model` rol kontrolü yapmıyor. `analyst` kullanıcısı modeli yeniden yükleyebiliyor, üstelik GET ile. Meta ve eşik de yenilenmiyor. | `@require_roles("admin")` ve POST. | Test |
| K9 | `app:125-129` | Genel sınır (saatte 50) `/health` ve `/metrics` için de geçerli. 51. istekte 429 dönüyor. Docker sağlık kontrolü (30 sn) yaklaşık 25 dakikada, Kubernetes ve Prometheus (10 sn) 10 dakikadan kısa sürede takılır; Kubernetes pod'ları yeniden başlatır. | Bu iki uca `@limiter.exempt`. | Test (429), Kod (etki) |
| K10 | `tests/conftest.py:24-27` | Testler bellek içi veritabanı **kullanmıyor**; ayar `create_app()` sonrası verildiği için etkisiz. Her koşu gerçek geliştirme veritabanına kayıt ekliyor. Şu an orada `testuser` (11 başvuru) ve şifresi repoda yazan **`admin_test` yöneticisi** var. | `DATABASE_URL`'i import'tan önce ayarlayın, iki hesabı veritabanından silin. | Test |

## 2. Yüksek

**Durum: Tüm maddelerde düzeltme yapıldı (2026-12-19).** Regresyon testleri: `tests/test_high_priority_regressions.py` ve `frontend/e2e/`. Tablolar düzeltme öncesi durumu anlatır.

Açık kalanlar:

- **Y22:** Başvuru tutarları artık her yerde ABD doları olarak gösterilir. Önceden TL düşünülerek girilmiş kayıtlar dönüştürülmedi.
- **Konut durumu farkı:** Model %80 kuralını konut durumunda hâlâ geçmiyor (0,75). Yeniden eğitim denemesi gelir diliminde de sınırın altında kaldı (0,758), bu yüzden mevcut model değiştirilmedi.
- **Y29-Y34:** Compose ve YAML söz dizimi doğrulandı; imajlar, CI ve Kubernetes gerçekten çalıştırılmadı.

Bu sırada kapananlar: O5, O22, O24, D8'deki zaman aşımı, D7'deki `middleware.ts`, `jspdf` ve `html2canvas`; O15'in override kısmı; O18'in DI metriği kısmı.

### Backend

| # | Yer | Sorun | Öneri | Kanıt |
|---|---|---|---|---|
| Y1 | `app:2044`, `app:816` | `/explain/<id>` sahiplik kontrolü yapmıyor, bir analist başkasının başvurusunu okuyabiliyor. Simülasyondaki `base_application_id` de aynı durumda. | Geçmiş ucundaki `analyst_id` filtresini uygulayın. | Test (`/explain`), Kod |
| Y2 | `app:2400` | `/api/dashboard-stats` herkese tüm başvuruların adını ve IP adresini döndürüyor. | Role göre filtreleyin, IP'yi çıkarın. | Test |
| Y3 | `app:2214-2255` | Aynı başvuruya ikinci override 500 veriyor (UNIQUE ihlali). | Var olan kaydı güncelleyin veya 409 dönün. | Test |
| Y4 | `app:1162`, `app:1196` | Override edilmiş bir başvuru silinemiyor (500). Tek bir böyle kayıt "geçmişi temizle"yi de tamamen bozuyor. | `ManualOverride` ilişkisine cascade tanımlayın veya yumuşak silme kullanın. | Test |
| Y5 | `app:2410-2421` | Toplam hacim yanlış: tek bir override onayı olunca yalnızca onlar toplanıyor. Testte gerçek onaylı hacim 2.491.161 iken 65.000 gösterdi. | `coalesce(final_decision, decision)` ile toplayın. | Test |
| Y6 | `app:1870-1879` | Kredi/gelir oranı, tutar ve gelirle karşılaştırılmıyor. 20.000 gelire 500.000 kredi, oran 0,01 yazılınca **onaylandı**. | Oranı sunucuda hesaplayın. | Test |
| Y7 | `app:1859-1868` | Negatif çalışma süresi ve negatif kredi geçmişi kabul ediliyor. `Infinity` 500 veriyor. | Alt/üst sınır ekleyin, `OverflowError` yakalayın. | Test |
| Y8 | `app:1904-1920` | Fraud retleri veritabanına ve denetim kaydına yazılmıyor. Geçmişte ve istatistikte görünmüyor, onay oranı olduğundan yüksek çıkıyor. | Bu kararları da kaydedin. | Kod |
| Y9 | `backend/app/utils/error_handlers.py:49` | Genel `Exception` yakalayıcısı 405 gibi HTTP hatalarını 500'e çeviriyor ve ham hata metnini (SQL dahil) istemciye veriyor. | `HTTPException`'ı olduğu gibi döndürün, 500'de genel mesaj verin. | Test |
| Y10 | `app:1473`, `app:1845` | Devre dışı bırakılan kullanıcı eski token'ıyla başvuru değerlendirmeye devam edebiliyor (token 12 saat geçerli). Şifre değişince de eski token'lar iptal edilmiyor. | Her istekte `is_active` kontrolü ve token iptali. | Test (devre dışı), Kod (şifre) |
| Y11 | `app:2596` ve genel | `JWT_ACCESS_TOKEN_EXPIRES`, `MAX_CONTENT_LENGTH`, `MODEL_PATH`, `MODEL_META_PATH` ortam değişkenleri okunmuyor. Örneğin token süresi 1 saat yazılı ama 12 saat, istek boyutu sınırsız. | Değişkenleri okuyun veya dosyalardan çıkarın. | Test (ilk ikisi), Kod |
| Y12 | `app:1578`, `app:2538`, `app:735` | Banka teklifi, Findeks ve `/health/startup` giriş istemiyor. Sonuncusu veritabanı adresini gösteriyor ve her çağrıda 187 MB'lık modeli okuyor. | `@jwt_required()` ekleyin, MD5'i önbelleğe alın. | Test |
| Y13 | `backend/seed_db.py:29-31` | Script her çalıştığında var olan `admin` şifresini `admin` yapıyor. | Var olan hesaba dokunmayın, şifreyi ortamdan alın. | Kod |
| Y14 | `app:125` | Ters vekil arkasında `ProxyFix` yok, tüm kullanıcılar nginx'in IP'si olarak görünür ve saatte 20 giriş hakkını paylaşır. | `ProxyFix` ekleyin. | Kod |

### Model ve adillik

| # | Yer | Sorun | Öneri | Kanıt |
|---|---|---|---|---|
| Y15 | `README.md` | README başarısı üretim modeliyle uyuşmuyor (aşağıdaki tablo). | README'yi ölçülen değerlerle güncelleyin. | Test |
| Y16 | `backend/app/utils/data_utils.py:7` | Faiz oranı ve kredi notu model girdisinden çıkarılıyor. A notu / %5 faiz ile G notu / %25 faiz **birebir aynı** sonucu verdi. Arayüz ve simülasyon önerileri bunları etkiliymiş gibi sunuyor. | Arayüzde belirtin, bu iki simülasyon önerisini kaldırın. | Test |
| Y17 | `app:2279-2300` | `/fairness/daily` sabit sahte oranlar döndürüyor, sonuç her gün DI 0,50 ve alarm. | Veritabanından hesaplayın. | Test |
| Y18 | `app:2426`, `pdf_report_service.py:288` | Adillik skoru için veri yoksa 0,85 uyduruluyor. PDF her rapora "80% Kuralı Uyumlu (0.85)" ve "Elektronik olarak onaylandı" yazıyor. | Veri yoksa "hesaplanmadı" gösterin. | Test |
| Y19 | `backend/app/services/drift_service.py:161-171` | 150'den az başvuruda canlı veriye 150 eğitim satırı karıştırılıyor, sapma gizleniyor. 80 kayıtla gelir PSI'ı 0,22 çıktı; yalnız canlı veriyle 1,11. | Karıştırmayı kaldırın, "yetersiz veri" durumu dönün. | Test |
| Y20 | `backend/fairness_analysis.py:325` | Adillik analizi üretim modeliyle çöküyor (`predict_proba` yok). Ayrıca tahmin 1 (ret) "onay" sayılıyor, oranlar ters. | Ortak tahmin fonksiyonu kullanın, onayı `y_pred == 0` sayın. | Test (çökme), Kod (ters oran) |
| Y21 | `backend/train_production_max_fair_model.py:65-90` | Değerlendirme, rastgele karar veren `predict()` ile yapılıyor (iki çağrı arasında kararların yaklaşık %13'ü değişti). Script, adilliği ölçmeden "100% fair" yazıyor. Meta dosyasında sürüm ve metrik yok, her yerde sürüm "unknown". | Ağırlıklı olasılıkla ölçün, sürüm ve metrikleri kaydedin. | Test |
| Y22 | Model geneli | Eğitim verisinin para birimi örneklerde dolar, arayüz ise TRY diyor ve geliri 1.000.000 ile sınırlıyor. TRY girilen değerler modelin eğitildiği ölçeğe uymaz. | Para birimini netleştirin, dönüşüm veya yeniden eğitim yapın. | Kod |

Üretim modelinin, eğitim koduyla aynı %20'lik test ayrımındaki ölçümü:

| Metrik | README | Ölçülen |
|---|---|---|
| Doğruluk | %93,03 | **%83,8** |
| Ret duyarlılığı (recall) | %72 | **%59,5** |
| Ret kesinliği (precision) | %96 | **%63,9** |
| ROC-AUC | `0.XX` (boş) | **0,754** |
| Gelir dilimi Q1/Q5 onay oranı | yok | 0,858 (%80 kuralını geçiyor) |
| Konut durumu en düşük/en yüksek onay oranı | yok | **0,749 (geçmiyor; kiracı %70,7, ev sahibi %94,4)** |

### Frontend

| # | Yer | Sorun | Öneri | Kanıt |
|---|---|---|---|---|
| Y23 | `pdf_report_service.py` | PDF'te ş, ğ, ı, İ harfleri **siyah kare** çıkıyor; Helvetica bunları desteklemiyor. | DejaVu Sans gibi bir TTF yazı tipi gömün. | Test |
| Y24 | `frontend/src/lib/api.ts:64-68` | 401'de token siliniyor ama ekran girişli kalıyor. Kullanıcı giriş ekranına dönmüyor, her istek hata veriyor. | 401'de store'un `logout()` fonksiyonunu çağırın. | Kod |
| Y25 | `ReportsView.tsx` | Raporlar sahte. "PDF" düğmesi `.pdf` uzantılı düz metin indiriyor, dosya açılmaz. | Gerçek rapora bağlayın veya sekmeyi kaldırın. | Kod |
| Y26 | `ApplicationForm.tsx:199-213` | Veri gelmezse uydurma SHAP değerleri ve **rastgele** fraud puanı gösteriliyor. | "Veri yok" gösterin. | Kod |
| Y27 | `package.json` | `npm audit`: 18 açık (3 kritik, 7 yüksek). `next` 16.3.0 kritik listede. | `npm audit fix`, ardından `next` güncellemesi ve test. | Test |
| Y28 | `frontend/e2e/auth.spec.ts` | E2E testleri sayfada olmayan metin ve placeholder'ları arıyor ("Hoş Geldiniz"), geçemez. | Seçicileri güncelleyin. | Kod |

### Docker, CI ve Kubernetes

| # | Yer | Sorun | Öneri | Kanıt |
|---|---|---|---|---|
| Y29 | `docker-compose.production.yml:47`, `docker-compose.local.yml` | Kök dizinde `Dockerfile.production` ve `Dockerfile` yok, ikisi de build olmaz. Bağlanan `model_production_fair.joblib` da yok. | `context: ./backend` ve doğru model adı. | Kod |
| Y30 | `.github/workflows/ci-cd.yml` | Kökte olmayan `requirements.txt`, `training_pipeline.py` ve `Dockerfile.production` kullanılıyor; CI ilk işte durur. | `backend/` yollarını düzeltin. | Kod |
| Y31 | `.gitignore` (`*.joblib`) | Üretim modeli repoda yok. Yeni klonda değerlendirme 503 döner, testlerin bir kısmı kalır. | Git LFS veya release dosyası ve indirme adımı. | Kod |
| Y32 | `backend/`, `frontend/` | İki klasörde de `.dockerignore` yok. Backend imajına `.env`, `.env.production` ve veritabanı; frontend imajına Windows `node_modules` ve `.env.local` girer. | İkisine de `.dockerignore` ekleyin. | Kod |
| Y33 | `docker-compose.yml:11` | `NEXT_PUBLIC_API_URL` çalışma anında veriliyor, Next.js ise build anında okur. `.env.local` nedeniyle arayüz 5001'e gider, API 5000'dedir. | Build argümanı olarak verin. | Test (5001 build çıktısında), Kod |
| Y34 | `k8s/configmap.yaml:14` | Veritabanı şifresi (`changeme`) ConfigMap'te açık. Dağıtım ayrıca repodaki yer tutucu secret'ları uyguluyor ve gerçek olanların üzerine yazar. | Secret'a taşıyın, `secrets.yaml`'ı CI'dan çıkarın. | Kod |
| Y35 | `backend/requirements.txt` | `xgboost`, `matplotlib`, `seaborn` eksik; temiz kurulumda eğitim ve adillik scriptleri çalışmaz. Birçok paket sürümsüz. | Ekleyin ve sürümleri sabitleyin. | Kod |
| Y36 | `backend/alembic/` | Migration yok, `sqlalchemy.url` örnek değerde, `target_metadata = None`. `make migrate` hata veriyor. | Alembic'i modele bağlayıp ilk migration'ı üretin. | Test |
| Y37 | `init_postgres.sql` | Tablolar ORM ile uyuşmuyor (`application_id` zorunlu, `final_decision` ve benzeri sütunlar yok). Bu şemada başvuru kaydı başarısız olur. | Dosyayı kaldırın, şemayı Alembic yönetsin. | Kod |

## 3. Orta

**Durum (2026-12-19):** O1-O16, O22 ve O24 düzeltildi. Açık: O17 (Swagger içeriği), O18 (DI dışındaki metrikler), O19, O20, O21, O23 (eski testlerdeki gevşek kontroller) ve O25.

| # | Yer | Sorun | Kanıt |
|---|---|---|---|
| O1 | `backend/start.py`, `frontend/.env.local` | Gerçek port 5001; `AGENTS.md`, `README`, `.env.example`, `start-dev.ps1`, `Makefile` ve Docker 5000 diyor. | Kod |
| O2 | `app:1727` | "YMO" aylık oran × 12. Akbank için %54,58 gösteriliyor, bileşik hesapla yaklaşık %70,5; dosya masrafı da dahil değil. | Test |
| O3 | `app:1586-1601` | Negatif tutar kabul ediliyor (taksit −305,60). `risk_score=0` gönderilince 0,20 sayılıyor. | Test |
| O4 | `ResultPanel.tsx:339` | Sabit kodlanmış oranlar "Gerçek Banka Kredi Teklifleri" ve "güncel faiz" diye sunuluyor. Reddedilen başvuruya da "Hemen Başvur" çıkıyor. | Kod |
| O5 | `app:2446` | Toplam hacim `$` ile, uygulamanın geri kalanı TRY/₺. | Test |
| O6 | `app:2451` | Haftalık grafik verisi sahte: altı gün 0, Pazar = toplam. | Test |
| O7 | `page.tsx:265` | Durum ışığı `healthy` bekliyor, API `up` dönüyor. Işık hep turuncu. | Kod |
| O8 | `store.ts:30-37` | Sayfa yenilenince kullanıcı adı ve rol kayboluyor, "Kullanıcı" yazıyor. | Kod |
| O9 | `ApplicationForm.tsx:58` | Geçmişten yüklenince 0 değerleri (örneğin 0 yıl çalışma) boş geliyor. TCKN kutusuna "Başvuru #…" yazılıyor. | Kod |
| O10 | `page.tsx` | Onay oranı 0 ise "—" görünüyor. Yeni başvurudan sonra kartlar yenilenmiyor. | Kod |
| O11 | `page.tsx:201` | Mobilde menü gizli ve alternatifi yok; diğer sekmelere geçilemiyor. | Kod |
| O12 | `ApplicationForm.tsx` | Form sınırları API'den farklı: tutar en az 100 (API 500), faiz en çok 100 (API 50). Seçim kutuları boş gönderilebiliyor, İngilizce hata dönüyor. | Kod |
| O13 | `ApplicationForm.tsx:182` | TCKN ve müşteri kimliği API'ye gönderilmiyor; kayıtlar rastgele kimlikle saklanıyor. | Kod |
| O14 | `app:886-919` | AI asistanı anahtar kelimeye göre hazır metin döndürüyor; OpenAI/Anthropic ayarları kullanılmıyor. Her açılışta eğitilen NLP modeli de kullanılmıyor. Sayı olmayan tahminde 500. | Test (500), Kod |
| O15 | `app:1276`, `app:1344`, `app:2225`, `app:2541` | Metin yerine sayı veya `null` gelince 500: kullanıcı oluşturmada şifre, override'da karar, Findeks'te harfli TCKN. Kayıt ucunda da aynı kod var. | Test |
| O16 | `backend/.env` | Canary modu %50 açık ama canary modeli yok. Yanıt "canary" diyor, hep ana model çalışıyor. | Test |
| O17 | `/apidocs` | Swagger açılıyor ama içinde hiç endpoint yok. | Test |
| O18 | `prometheus/alerts.yml`, `generate_dashboards.py` | Alarmlar ve Grafana panelleri uygulamanın üretmediği metriklere bakıyor (`model_accuracy`, `http_requests_total`, `system_cpu_usage_percent`). DI metriği hiç güncellenmediği için 0 kalır ve adillik alarmını sürekli tetikler. | Kod |
| O19 | `docker-compose.production.yml` | Prometheus; alertmanager, node, redis ve postgres exporter'larını hedefliyor ama bu servisler tanımlı değil. | Kod |
| O20 | `backend/decision_management.py` | Hiç kaydedilmemiş ölü kod. Bağlansa da çalışmaz: token'daki kullanıcı adını sayısal ID sanıyor, `admin` rolünün limiti 0, kararlar İngilizce. | Kod |
| O21 | `backend/compliance.py:366` | İtiraz çözülünce durum `UNDER_REVIEW` kalıyor, süresi geçmiş listesinden hiç çıkmıyor. | Kod |
| O22 | `Makefile`, `AGENTS.md` | `cd backend && pytest tests/` çalışmıyor, `backend/tests` yok. Doğrusu kökten `pytest`. `make fairness-check` de hata veriyor. | Test |
| O23 | `tests/test_api_endpoints.py` | Bazı testler hatayı yakalayamaz: negatif yaş ve gelir için `in [200, 400]` kabul ediliyor. Simülasyon, silme ve PDF uçlarının testi yok. | Kod |
| O24 | `app:2463` | Drift ucunda `window=-1` sınırsız sorguya dönüşüyor. | Test |
| O25 | Veritabanı | Aynı adlı üç `finwise_credit.db` var (kök `instance/`, `backend/`, `backend/instance/`). Çalışan sürüm `backend/instance/` içindeki. | Test |

## 4. Düşük ve temizlik

**Durum (2026-12-19):** D1 ve D7 tamam. D4'te kurulum bölümü ve sondaki sohbet metni düzeltildi, README'nin kalanı eski. Diğerleri açık.

| # | Yer | Sorun |
|---|---|---|
| D1 | `frontend/` | ESLint: 31 hata, 7 uyarı (çoğu `any`, birkaçı effect içinde `setState`). TypeScript kontrolü temiz. |
| D2 | `.venv` | `black` ve `ruff` kurulu değil; `AGENTS.md` kuralı uygulanamıyor. |
| D3 | `log.txt` | 7.352 satırlık editör günlüğü git'te izleniyor ve sürekli değişiyor. |
| D4 | `README.md` | Olmayan dosyalar (`app.py`, `kredi_basvuru_sistemi.py`) ve uçlar anlatılıyor. Sonunda AI sohbetinden kalma metin var ("Sırada ne var Berat?"). |
| D5 | `generate_dashboards.py:4,268` | Mutlak Windows yolu yazılı, başka makinede yanlış yere yazar. |
| D6 | `backend/app/routes/` | Kullanılmayan blueprint'ler; gerçekleri `app` içinde. |
| D7 | `frontend/` | Kullanılmayanlar: `NewApplicationModal.tsx`, `lib/auth.ts`, boş `middleware.ts`, `jspdf`, `html2canvas`. |
| D8 | `backend/test_fraud.py` | Eski port (8000) ve `admin/admin` ile çalışan elle test scripti. |
| D9 | `docs/`, `postman/`, `scripts/` | `admin/admin123` bilgisi birçok dosyada geçiyor. |
| D10 | Git geçmişi | Silinmiş model dosyaları (üçü 37-41 MB) geçmişte duruyor, klonu büyütüyor. |
| D11 | `.env.example` | `REGISTRATION_MODE=open` geçersiz; kod bunu `closed` sayar. |

---

## Sağlam olanlar

- 60 testin tamamı geçiyor (O23'teki kısıtla).
- TypeScript kontrolü ve frontend production build hatasız.
- Git geçmişinde gerçek `.env` dosyası veya API anahtarı bulunmadı.
- Başvuru geçmişi ve PDF uçlarında sahiplik filtresi var; şifreler hash'li saklanıyor.

## Önerilen sıra

1. **Güvenlik:** K1, K2, K8, K10, Y1, Y13
2. **Yanlış sonuç ve veri kaybı:** K3, K4, K5, Y3, Y4, Y5, Y6
3. **Yanıltıcı gösterimler:** K6, K7, Y15, Y17, Y18, Y19, Y23, Y25, Y26
4. **Dağıtım:** K9 ve Y29-Y37
5. Kalan orta ve düşük maddeler

## Kapsam dışı kalanlar

- Docker, Kubernetes, CI ve Playwright çalıştırılmadı; arayüz tarayıcıda açılmadı.
- `backend/archive/`, `backend/experiments/`, `tests/legacy_scripts/`, `scripts/` klasörünün çoğu ve `docs/` metinleri satır satır incelenmedi.
