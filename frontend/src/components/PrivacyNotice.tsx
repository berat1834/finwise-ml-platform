"use client";

import React, { useEffect } from "react";
import { X } from "lucide-react";

/** Same value as PRIVACY_NOTICE_VERSION in backend/app_v2_secure.py; change both together. */
export const PRIVACY_NOTICE_VERSION = "2026-12-22";

const SECTIONS: { title: string; body: React.ReactNode }[] = [
  {
    title: "1. Veri sorumlusu",
    body: <p>FinWise bir üniversite ders projesidir; banka ya da şirket değildir. Veri sorumlusu projenin geliştiricisi Berat&apos;tır. İletişim: <a href="mailto:beratbaylan123@gmail.com" className="underline">beratbaylan123@gmail.com</a></p>,
  },
  {
    title: "2. Hangi verilerinizi işliyoruz?",
    body: (
      <ul className="list-disc pl-5 space-y-1">
        <li><strong>Hesap bilgileri:</strong> kullanıcı adı, e-posta ve şifrenizin geri çevrilemeyen özeti. Şifrenizin kendisi saklanmaz.</li>
        <li><strong>Başvuru bilgileri:</strong> ad soyad (isteğe bağlı), yaş, yıllık gelir, çalışma süresi, ev durumu, istenen kredi tutarı ve amacı, kredi geçmişi süresi, geçmişte ödenmemiş borç olup olmadığı, para birimi ve sonuç.</li>
        <li><strong>Güvenlik kayıtları:</strong> giriş zamanları, yapılan işlemler, IP adresi ve tarayıcı bilgisi.</li>
      </ul>
    ),
  },
  {
    title: "3. Neden işliyoruz ve hukuki sebebi nedir?",
    body: (
      <ul className="list-disc pl-5 space-y-1">
        <li>Geri ödenmeme riskinizi tahmin etmek, sonucu, nedenlerini ve başvuru geçmişinizi göstermek: hizmetin sunulması için gereklidir (KVKK m. 5/2-c).</li>
        <li>Hesabınızı korumak ve kötüye kullanımı önlemek: meşru menfaat (KVKK m. 5/2-f).</li>
        <li>Bu işlemler hizmetin kendisi için gerekli olduğundan ayrıca açık rıza istenmez.</li>
      </ul>
    ),
  },
  {
    title: "4. Verileriniz kimlere aktarılır?",
    body: <p>Hiçbir üçüncü kişiye ve yurt dışına aktarılmaz. Bir bankanın bağlantısına tıklamak o bankaya bilgi göndermez; başvuruyu bankanın kendi sitesinde ayrıca yaparsınız. Başvurunuzu yalnızca siz ve sistemdeki banka çalışanı rolündeki kullanıcılar görebilir.</p>,
  },
  {
    title: "5. Otomatik değerlendirme",
    body: <p>Sonuç, bir makine öğrenmesi modelinin tahminidir; kredi kararı değildir. Yalnızca otomatik analiz sonucu aleyhinize bir sonuç çıktığını düşünüyorsanız itiraz edebilirsiniz (KVKK m. 11/1-g).</p>,
  },
  {
    title: "6. Ne kadar saklanır?",
    body: <p>Hesabınızı silene kadar. Hesabınızı silince başvurularınız da silinir; güvenlik kayıtları, kim olduğunuzu gösteren bilgiler çıkarılarak saklanır.</p>,
  },
  {
    title: "7. Haklarınız (KVKK m. 11)",
    body: (
      <>
        <p>Verilerinizin işlenip işlenmediğini öğrenme, bilgi isteme, işlenme amacını öğrenme, aktarıldığı kişileri bilme, düzeltilmesini ve silinmesini isteme, itiraz etme ve zararınızın giderilmesini isteme haklarına sahipsiniz.</p>
        <p className="mt-2"><strong>Ayarlar</strong> sayfasından verilerinizi indirebilir, e-postanızı ve kullanıcı adınızı düzeltebilir, hesabınızı silebilirsiniz. Diğer talepler için 1. maddedeki adrese yazın.</p>
      </>
    ),
  },
];

export function PrivacyNoticeText() {
  return (
    <div className="space-y-4 text-sm text-slate-700 dark:text-slate-200">
      {SECTIONS.map((s) => (
        <section key={s.title}>
          <h3 className="font-bold text-slate-900 dark:text-white mb-1">{s.title}</h3>
          {s.body}
        </section>
      ))}
      <p className="text-xs text-slate-500 dark:text-slate-400">Sürüm: 22 Aralık 2026. Bu metin bir eğitim projesi için hazırlanmıştır ve hukuki danışmanlık yerine geçmez.</p>
    </div>
  );
}

export default function PrivacyNoticeDialog({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50" onClick={onClose} aria-hidden="true" />
      <div role="dialog" aria-modal="true" aria-labelledby="privacy-title" className="relative w-full max-w-2xl max-h-[85vh] overflow-auto bg-white dark:bg-dark-800 rounded-2xl shadow-2xl p-6">
        <div className="flex items-start justify-between gap-4 mb-4">
          <h2 id="privacy-title" className="text-lg font-bold text-slate-900 dark:text-white">Kişisel Verilerin Korunması Aydınlatma Metni</h2>
          <button type="button" onClick={onClose} aria-label="Kapat" className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-dark-700 text-slate-500"><X size={20} /></button>
        </div>
        <PrivacyNoticeText />
        <button type="button" onClick={onClose} className="mt-6 w-full py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-semibold">Kapat</button>
      </div>
    </div>
  );
}
