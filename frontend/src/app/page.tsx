"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, X, ChevronDown, LogOut } from "lucide-react";
import clsx from "clsx";
import { LogoDgiFull, LogoDgiWhite, ColumnWhite, ColumnNavy } from "@/components/Logos";
import { Colonnade, StepRuler } from "@/components/Motifs";
import { IconIdCard, IconColonnade, IconBriefcaseGear, IconOpenBook } from "@/components/FiscalIcons";
import { getMe, logout, type MeResponse } from "@/lib/api";

type Lang = "fr" | "ar";

// ── Page ───────────────────────────────────────────────────────────────────

export default function LandingPage() {
  const [lang, setLang]   = useState<Lang>("fr");
  const [stage, setStage] = useState<"idle" | "name">("idle");
  const [me, setMe]       = useState<MeResponse | null>(null);
  const router            = useRouter();
  const isAr              = lang === "ar";

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir  = isAr ? "rtl" : "ltr";
  }, [lang, isAr]);

  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
  }, []);

  async function handleLogout() {
    await logout();
    setMe(null);
  }

  function openChat(name?: string) {
    const params = new URLSearchParams({ lang });
    if (name) params.set("name", name);
    router.push(`/chat?${params.toString()}`);
  }

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <Header lang={lang} setLang={setLang} me={me} onLogout={handleLogout} />
      <Hero    lang={lang} onAsk={() => setStage("name")} />
      <HowItWorks lang={lang} />
      <Audience   lang={lang} onAsk={() => setStage("name")} />
      <Disclaimer lang={lang} />
      <Footer  lang={lang} />

      {stage === "name" && (
        <NameDialog
          lang={lang}
          onClose={() => setStage("idle")}
          onSubmit={(n) => { setStage("idle"); openChat(n); }}
        />
      )}
    </div>
  );
}

// ── Header ─────────────────────────────────────────────────────────────────

function Header({ lang, setLang, me, onLogout }: {
  lang: Lang; setLang: (l: Lang) => void; me: MeResponse | null; onLogout: () => void;
}) {
  const isAr = lang === "ar";
  return (
    <header className="bg-paper border-b border-navy-900/10">
      <div className="max-w-[1200px] mx-auto px-8 h-[78px] flex items-center justify-between gap-6">
        <a href="/" className="flex items-center" aria-label="DGI">
          <LogoDgiFull height={56} />
        </a>
        <nav className="flex items-center gap-7">
          <a href="#how"      className="text-[14px] font-medium text-grey-700 hover:text-navy-800 transition-colors">
            {isAr ? "كيف يعمل" : "Fonctionnement"}
          </a>
          <a href="#audience" className="text-[14px] font-medium text-grey-700 hover:text-navy-800 transition-colors">
            {isAr ? "لمن" : "Pour qui"}
          </a>
          <a href="/admin" className="text-[14px] font-medium text-grey-700 hover:text-navy-800 transition-colors">
            {isAr ? "إدارة" : "Administration"}
          </a>
          {me ? (
            <UserMenu me={me} lang={lang} onLogout={onLogout} />
          ) : (
            <a
              href="/login"
              className="text-[13px] font-semibold text-white bg-navy-700 hover:bg-navy-600 rounded-full px-4 py-2 transition-colors"
            >
              {isAr ? "تسجيل الدخول" : "Connexion"}
            </a>
          )}
          <div className={clsx(
            "flex items-center gap-2",
            isAr ? "pr-5 mr-2 border-r border-navy-900/15" : "pl-5 ml-2 border-l border-navy-900/15"
          )}>
            <button
              onClick={() => setLang("fr")}
              className={clsx("px-1.5 py-1 text-[13px] font-semibold transition-colors", lang === "fr" ? "text-navy-800" : "text-grey-500")}
            >FR</button>
            <span className="text-grey-400">·</span>
            <button
              onClick={() => setLang("ar")}
              className={clsx("px-1.5 py-1 text-[13px] font-semibold transition-colors", lang === "ar" ? "text-navy-800" : "text-grey-500")}
            >عربي</button>
          </div>
        </nav>
      </div>
    </header>
  );
}

// ── User menu (avatar pill + dropdown) ────────────────────────────────────

function UserMenu({ me, lang, onLogout }: { me: MeResponse; lang: Lang; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const isAr = lang === "ar";
  const spaceHref = me.role === "user" ? "/chat" : "/admin";
  const initial = (me.name || me.email || "?").trim().charAt(0).toUpperCase();

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center gap-2 pl-1.5 pr-2.5 py-1.5 rounded-full border border-navy-900/12 hover:bg-navy-050 transition-colors"
      >
        <span className="w-7 h-7 rounded-full bg-navy-700 text-white text-[12px] font-bold flex items-center justify-center flex-shrink-0">
          {initial}
        </span>
        <span className="text-[13px] font-semibold text-navy-800 max-w-[110px] truncate">{me.name}</span>
        <ChevronDown size={14} className={clsx("text-grey-500 transition-transform flex-shrink-0", open && "rotate-180")} />
      </button>

      {open && (
        <div
          className={clsx(
            "absolute top-[calc(100%+8px)] w-48 bg-white border border-navy-900/10 rounded-xl shadow-3 py-1.5 z-20",
            isAr ? "left-0" : "right-0"
          )}
        >
          <a
            href={spaceHref}
            className="block px-4 py-2.5 text-[13px] font-medium text-navy-800 hover:bg-navy-050 transition-colors"
          >
            {isAr ? "مساحتي" : "Mon espace"}
          </a>
          <button
            onClick={onLogout}
            className="w-full text-left px-4 py-2.5 text-[13px] font-medium text-red-600 hover:bg-red-50 transition-colors flex items-center gap-2"
          >
            <LogOut size={13} />
            {isAr ? "تسجيل الخروج" : "Déconnexion"}
          </button>
        </div>
      )}
    </div>
  );
}

// ── Hero ───────────────────────────────────────────────────────────────────

function Hero({ lang, onAsk }: { lang: Lang; onAsk: () => void }) {
  const isAr = lang === "ar";
  return (
    <section className="relative overflow-hidden dgi-hero-bg text-white">
      <ColumnWhite size={1000} className="dgi-watermark" />
      <Colonnade tone="onNavy" className="absolute inset-x-0 bottom-0 h-9 md:h-11 w-full" />
      <div className="relative z-10 max-w-[1200px] mx-auto px-8 py-24 md:py-28">
        <div className={clsx("eyebrow eyebrow-on-navy mb-7", isAr && "tracking-[0.06em]")}>
          {isAr ? "خدمة رسمية · مركز الإعلام الجبائي عن بعد" : "Service officiel · Centre d'Information Fiscale à Distance"}
        </div>
        <h1
          className={clsx(
            "font-bold leading-[1.02] tracking-[-0.025em] max-w-[760px]",
            isAr ? "font-arabic text-[64px] md:text-[72px] tracking-normal leading-[1.15]"
                 : "text-[56px] md:text-[78px]"
          )}
        >
          {isAr ? (<>الجباية أقرب،<br/>أوضح، وأسهل.</>)
                : (<>La fiscalité,<br/>plus claire.</>)}
        </h1>
        <p className={clsx(
          "mt-7 mb-9 text-[18px] md:text-[19px] leading-[1.55] max-w-[560px]",
          "text-white/78",
          isAr && "font-arabic leading-[1.75]"
        )}>
          {isAr
            ? "اطرح سؤالك حول الضرائب باللغة العربية أو الفرنسية. سأرشدك إلى الجواب الرسمي من مصادر الإدارة العامة للأداءات."
            : "Posez votre question en français ou en arabe. L'assistant vous oriente vers la réponse officielle, sourcée dans le code fiscal."}
        </p>
        <div className="flex gap-3.5 flex-wrap">
          <button
            onClick={onAsk}
            className="inline-flex items-center gap-2 bg-navy-700 hover:bg-navy-600 active:scale-[0.99] text-white font-semibold text-[15px] rounded-xl px-6 py-3.5 shadow-on-navy transition-all duration-150 ease-out-soft"
          >
            {isAr ? "اطرح سؤالك" : "Poser une question"}
            <ArrowRight size={18} className={isAr ? "rotate-180" : ""} />
          </button>
          <a
            href="#how"
            className="inline-flex items-center gap-2 text-white font-semibold text-[15px] rounded-xl px-6 py-3.5 border border-white/28 hover:bg-white/10 transition-colors"
          >
            {isAr ? "كيف يعمل" : "Voir un exemple"}
          </a>
        </div>
        <div className="flex gap-2.5 mt-12 flex-wrap">
          {(isAr
            ? ["آمن ومحدّث", "مصادر رسمية فقط", "متاح ٢٤/٧"]
            : ["Sécurisé · à jour", "Sources officielles", "Disponible 24/7"]
          ).map((p) => (
            <span key={p} className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[13px] font-medium bg-white/8 text-white/78 border border-white/12">
              {p}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Disclaimer ─────────────────────────────────────────────────────────────

function Disclaimer({ lang }: { lang: Lang }) {
  const isAr = lang === "ar";
  return (
    <div className="border-t border-navy-900/10 py-5">
      <div className="max-w-[1100px] mx-auto px-8">
        <p className={clsx(
          "text-[12.5px] leading-[1.6] text-grey-500 text-center italic m-0",
          isAr && "font-arabic leading-[1.75] not-italic"
        )} dir="auto">
          <span className="font-semibold not-italic text-grey-700">
            {isAr ? "للاسترشاد فقط · " : "À titre indicatif · "}
          </span>
          {isAr
            ? "يقدم هذا المساعد معلومات عامة لا تحل محل رأي خبير جبائي من مركز الإعلام الجبائي عن بعد."
            : "Cet assistant fournit des informations générales et ne remplace pas l'avis d'un expert fiscal de la CIFD."}
        </p>
      </div>
    </div>
  );
}

// ── How it works ───────────────────────────────────────────────────────────

function HowItWorks({ lang }: { lang: Lang }) {
  const isAr = lang === "ar";
  const steps = isAr
    ? [
        { n: "١", t: "اطرح",     d: "اكتب سؤالك ببساطة، كأنك تخاطب موظفا في مكتب الاستقبال." },
        { n: "٢", t: "تلقّى",   d: "تحصل على جواب واضح، مع المرجع القانوني والمادة الدقيقة." },
        { n: "٣", t: "تحقّق",  d: "افتح المصدر الرسمي مباشرة من الإجابة لمراجعة النص الكامل." },
      ]
    : [
        { n: "1", t: "Demandez", d: "Écrivez votre question simplement, comme à un guichet." },
        { n: "2", t: "Recevez",  d: "Une réponse claire, avec la référence légale et l'article exact." },
        { n: "3", t: "Vérifiez", d: "Ouvrez la source officielle d'un clic pour lire le texte complet." },
      ];

  return (
    <section id="how" className="border-t border-navy-900/10 py-20 md:py-24">
      <div className="max-w-[1200px] mx-auto px-8">
        <div className="eyebrow mb-3.5">{isAr ? "كيف يعمل" : "Comment ça marche"}</div>
        <h2 className={clsx(
          "text-[32px] md:text-[44px] font-bold tracking-[-0.02em] text-navy-900 leading-[1.08] mb-14 max-w-[720px]",
          isAr && "font-arabic"
        )}>
          {isAr ? "ثلاث خطوات بسيطة." : "Trois étapes simples."}
        </h2>
        <StepRuler count={3} className="hidden md:block mb-3" />
        <div className="grid md:grid-cols-3 gap-12">
          {steps.map((s) => (
            <div key={s.n}>
              <div className="font-serif italic font-medium text-[80px] leading-none text-gold-600/85 mb-4">{s.n}</div>
              <h3 className={clsx("text-[24px] md:text-[26px] font-bold text-navy-900 mb-2.5", isAr && "font-arabic")}>{s.t}</h3>
              <p className={clsx("text-[16px] leading-[1.6] text-grey-700 max-w-[320px]", isAr && "font-arabic")}>{s.d}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Audience cards ─────────────────────────────────────────────────────────

function Audience({ lang, onAsk }: { lang: Lang; onAsk: () => void }) {
  const isAr = lang === "ar";
  const items = isAr
    ? [
        { Icon: IconIdCard,       t: "الأفراد",        d: "تصريحات سنوية، خصم على المنبع، الجواز الضريبي.",  ex: ["كيف أصرّح بدخلي؟", "ما هي التخفيضات الممكنة؟"] },
        { Icon: IconColonnade,    t: "المؤسسات",      d: "ضريبة الشركات، الأداء على القيمة المضافة، السلف.", ex: ["نسبة الضريبة على الشركات", "تصريح الأداء على القيمة المضافة"] },
        { Icon: IconBriefcaseGear, t: "المهن الحرة",   d: "النظام التقديري، المحاسبة المبسطة.",              ex: ["شروط النظام التقديري", "النشاط غير الخاضع للأداء"] },
        { Icon: IconOpenBook,     t: "الطلبة والباحثين", d: "النصوص، الدراسات، الإحصائيات.",                 ex: ["شرح الفصل ٢٣", "إحصائيات ٢٠٢٤"] },
      ]
    : [
        { Icon: IconIdCard,       t: "Particuliers",         d: "Déclarations annuelles, retenue à la source, attestations.", ex: ["Comment déclarer mes revenus ?", "Quelles déductions possibles ?"] },
        { Icon: IconColonnade,    t: "Entreprises",          d: "IS, TVA, acomptes provisionnels, obligations.",                ex: ["Taux de l'IS", "Déclaration TVA mensuelle"] },
        { Icon: IconBriefcaseGear, t: "Professions libérales", d: "Régime forfaitaire, comptabilité simplifiée.",                ex: ["Conditions du forfait", "Activités non imposables"] },
        { Icon: IconOpenBook,     t: "Étudiants & chercheurs", d: "Textes, notes communes, statistiques.",                      ex: ["Article 23 expliqué", "Statistiques fiscales 2024"] },
      ];

  return (
    <section id="audience" className="bg-paper-warm py-20 md:py-24">
      <div className="max-w-[1200px] mx-auto px-8">
        <div className="eyebrow mb-3.5">{isAr ? "لمن" : "Pour qui"}</div>
        <h2 className={clsx(
          "text-[32px] md:text-[44px] font-bold tracking-[-0.02em] text-navy-900 leading-[1.08] mb-14 max-w-[720px]",
          isAr && "font-arabic"
        )}>
          {isAr ? "خدمة واحدة، أربع جماهير." : "Un service, quatre publics."}
        </h2>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-[18px]">
          {items.map(({ Icon, t, d, ex }) => (
            <button
              key={t}
              onClick={onAsk}
              className="text-left bg-white border border-navy-900/10 rounded-xl p-7 flex flex-col gap-3 shadow-1 hover:shadow-3 hover:-translate-y-0.5 transition-all duration-200 ease-out-soft group"
            >
              <div className="w-11 h-11 rounded-lg bg-navy-050 text-navy-700 flex items-center justify-center mb-1">
                <Icon size={22} strokeWidth={1.5} />
              </div>
              <h3 className={clsx("text-[20px] font-bold text-navy-900", isAr && "font-arabic")}>{t}</h3>
              <p className={clsx("text-[14px] leading-[1.55] text-grey-700 m-0", isAr && "font-arabic")}>{d}</p>
              <div className="flex flex-col gap-1.5 mt-1 items-start">
                {ex.map((e) => (
                  <span key={e} className="inline-flex items-center px-3.5 py-1.5 rounded-full text-[13px] italic bg-paper-warm border border-navy-900/10 text-grey-700">
                    « {e} »
                  </span>
                ))}
              </div>
              <div className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-navy-700 mt-auto pt-3.5 border-t border-navy-900/10">
                <span>{isAr ? "ابدأ" : "Commencer"}</span>
                <ArrowRight size={14} className={clsx("transition-transform duration-150 ease-out-soft group-hover:translate-x-0.5", isAr && "rotate-180 group-hover:-translate-x-0.5")} />
              </div>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Footer ─────────────────────────────────────────────────────────────────

function Footer({ lang }: { lang: Lang }) {
  const isAr = lang === "ar";
  return (
    <footer className="bg-navy-800 text-white mt-auto">
      <Colonnade tone="onNavy" className="h-6 w-full opacity-80" />
      <div className="max-w-[1200px] mx-auto px-8 pt-14 pb-6 grid grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr] gap-12">
        <div className="flex flex-col gap-3">
          <LogoDgiWhite height={64} />
          <p className={clsx("text-[13px] leading-[1.6] text-white/78 max-w-[280px] m-0 mt-1", isAr && "font-arabic")}>
            {isAr
              ? "الإدارة العامة للأداءات · وزارة المالية · الجمهورية التونسية"
              : "Direction Générale des Impôts · Ministère des Finances · République Tunisienne"}
          </p>
        </div>
        <FooterCol
          head={isAr ? "الخدمة" : "Service"}
          links={isAr ? ["كيف يعمل", "الأسئلة الشائعة", "اتصل بنا"] : ["Fonctionnement", "Questions fréquentes", "Nous contacter"]}
          rtl={isAr}
        />
        <FooterCol
          head={isAr ? "روابط مفيدة" : "Liens utiles"}
          links={isAr ? ["الموقع الرسمي للإدارة", "وزارة المالية", "النصوص القانونية"] : ["Site officiel DGI", "Ministère des Finances", "Textes officiels"]}
          rtl={isAr}
        />
        <FooterCol
          head={isAr ? "قانوني" : "Légal"}
          links={isAr ? ["الخصوصية", "إمكانية الوصول", "شروط الاستعمال"] : ["Confidentialité", "Accessibilité", "Mentions légales"]}
          rtl={isAr}
        />
      </div>
      <div className="max-w-[1200px] mx-auto px-8 pb-6 mt-2 pt-6 border-t border-white/10 flex flex-wrap justify-between gap-4 text-[12px] text-white/55">
        <span>© {new Date().getFullYear()} {isAr ? "الجمهورية التونسية · الإدارة العامة للأداءات" : "République Tunisienne · DGI"}</span>
        <span>{isAr ? "خدمة ذكاء اصطناعي تجريبية — تحقق دائما من المصدر الرسمي" : "Service IA expérimental — vérifiez toujours la source officielle"}</span>
      </div>
    </footer>
  );
}

function FooterCol({ head, links, rtl }: { head: string; links: string[]; rtl: boolean }) {
  return (
    <div className="flex flex-col gap-3">
      <p className={clsx("text-[12px] font-bold uppercase tracking-[0.16em] text-gold-300 mb-0.5", rtl && "tracking-[0.06em]")}>{head}</p>
      {links.map((l) => (
        <a key={l} href="#" className={clsx("text-[14px] text-white/78 hover:text-white transition-colors", rtl && "font-arabic")}>
          {l}
        </a>
      ))}
    </div>
  );
}

// ── Name dialog ────────────────────────────────────────────────────────────

function NameDialog({ lang, onClose, onSubmit }: {
  lang: Lang;
  onClose: () => void;
  onSubmit: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const isAr = lang === "ar";

  useEffect(() => {
    const t = setTimeout(() => inputRef.current?.focus(), 50);
    function onEsc(e: KeyboardEvent) { if (e.key === "Escape") onClose(); }
    window.addEventListener("keydown", onEsc);
    return () => { clearTimeout(t); window.removeEventListener("keydown", onEsc); };
  }, [onClose]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    onSubmit(name.trim());
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 dgi-fade-up"
      style={{ background: "rgba(18,37,72,0.55)", backdropFilter: "blur(6px)" }}
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-[460px] bg-paper rounded-2xl shadow-4 p-9 overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <ColumnNavy size={200} className="absolute -right-7 -bottom-7 opacity-[0.06] pointer-events-none" />
        <button
          onClick={onClose}
          aria-label={isAr ? "إغلاق" : "Fermer"}
          className="absolute top-3 right-3 w-9 h-9 rounded-full text-grey-500 hover:text-navy-800 hover:bg-grey-100 flex items-center justify-center transition-colors"
        >
          <X size={16} />
        </button>

        <div className="eyebrow mb-3">{isAr ? "قبل أن نبدأ" : "Avant de commencer"}</div>
        <h2 className={clsx(
          "text-[24px] md:text-[26px] font-bold text-navy-900 leading-[1.2] mb-1.5",
          isAr && "font-arabic"
        )}>
          {isAr ? "كيف ننادي عليك؟" : "Comment vous appelez-vous ?"}
        </h2>
        <p className={clsx("text-[14px] text-grey-700 leading-[1.55] mb-5", isAr && "font-arabic")}>
          {isAr
            ? "نستعمل اسمك فقط داخل المحادثة. لا يُحفظ ولا يُرسل لأي جهة."
            : "Nous utilisons votre prénom uniquement à l'écran. Il n'est ni sauvegardé ni partagé."}
        </p>

        <form onSubmit={submit}>
          <label htmlFor="dgi-name" className="block text-[12px] font-semibold text-navy-800 mb-1.5">
            {isAr ? "الاسم أو اللقب" : "Prénom"}
          </label>
          <input
            id="dgi-name"
            ref={inputRef}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={isAr ? "مثلا: محمد" : "Ex. Alex"}
            maxLength={40}
            autoComplete="given-name"
            className="w-full bg-white border border-navy-900/15 rounded-lg px-3.5 py-3 text-[15px] text-navy-900 outline-none transition-all focus:border-navy-700"
          />
          <p className="text-[11px] text-grey-500 mt-1.5 ml-0.5">
            {isAr ? "اختياري — يمكنك تخطي هذه الخطوة." : "Optionnel — vous pouvez passer cette étape."}
          </p>

          <div className={clsx("flex gap-2.5 items-center mt-6", isAr && "flex-row-reverse")}>
            <button
              type="button"
              onClick={() => onSubmit("")}
              className="text-[13px] font-semibold text-grey-700 hover:text-navy-800 px-1.5 py-2.5 transition-colors"
            >
              {isAr ? "تخطّي" : "Passer"}
            </button>
            <button
              type="submit"
              disabled={!name.trim()}
              className={clsx(
                "inline-flex items-center gap-2 bg-navy-700 hover:bg-navy-600 text-white font-semibold text-[14px] rounded-lg px-5 py-3 transition-colors disabled:bg-grey-300 disabled:text-grey-500 disabled:cursor-not-allowed",
                isAr ? "mr-auto" : "ml-auto"
              )}
            >
              {isAr ? "ابدأ المحادثة" : "Commencer"}
              <ArrowRight size={14} className={isAr ? "rotate-180" : ""} strokeWidth={2.4} />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
