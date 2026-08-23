"use client";

import { Suspense, useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import {
  ChevronDown, HelpCircle, Phone, MessageSquare,
} from "lucide-react";
import clsx from "clsx";
import { LogoDgiFull, ColumnNavy, ColumnWhite } from "@/components/Logos";
import { Colonnade } from "@/components/Motifs";
import { IconAssistant, IconShieldCheck, IconLockDot, IconCompass } from "@/components/FiscalIcons";

type Lang = "fr" | "ar";
type FaqIcon = typeof IconAssistant;

interface FaqItem  { q: string; a: string; }
interface FaqSection { cat: string; icon: FaqIcon; items: FaqItem[]; }

// ── Content data ──────────────────────────────────────────────────────────────

const FAQ_FR: FaqSection[] = [
  {
    cat: "L'assistant",
    icon: IconAssistant,
    items: [
      {
        q: "Qu'est-ce que l'Assistant Fiscal DGI ?",
        a: "C'est un outil d'information mis à disposition par la Direction Générale des Impôts. Il répond à vos questions fiscales en s'appuyant exclusivement sur les textes officiels : Code Général des Impôts, notes communes, circulaires et fiches documentaires publiées par la DGI.",
      },
      {
        q: "Quels sujets l'assistant couvre-t-il ?",
        a: "L'assistant couvre l'ensemble du droit fiscal tunisien : impôt sur le revenu des personnes physiques, impôt sur les sociétés, TVA, droits d'enregistrement, retenue à la source, obligations déclaratives, régimes forfaitaires, et bien d'autres thématiques.",
      },
      {
        q: "Puis-je poser mes questions en arabe ?",
        a: "Oui. L'assistant comprend et répond en français comme en arabe. Vous pouvez alterner les deux langues au sein d'une même session.",
      },
      {
        q: "Puis-je poser plusieurs questions à la suite ?",
        a: "Oui, l'assistant maintient le contexte de la conversation. Vous pouvez affiner votre question, demander une précision ou changer de sujet au fil de la discussion.",
      },
    ],
  },
  {
    cat: "Fiabilité & Sources",
    icon: IconShieldCheck,
    items: [
      {
        q: "Les réponses sont-elles officielles ?",
        a: "Les réponses sont générées à partir des documents officiels de la DGI uniquement. Chaque réponse est accompagnée de ses sources : document, section et extrait du texte original. Vérifiez toujours les sources avant toute décision.",
      },
      {
        q: "Comment les sources sont-elles affichées ?",
        a: "Sous chaque réponse, la section « Sources officielles » liste les documents utilisés. Cliquez sur une carte source pour ouvrir le PDF original dans une fenêtre intégrée, ou téléchargez-le directement.",
      },
      {
        q: "Que faire si une réponse me semble incorrecte ?",
        a: "Consultez les sources citées en bas de réponse. En cas de doute, contactez la CIFD pour une confirmation officielle. L'assistant est un outil d'orientation, non un avis juridique opposable.",
      },
      {
        q: "Les informations sont-elles à jour ?",
        a: "Le corpus documentaire est mis à jour régulièrement. En cas de doute sur l'applicabilité d'un texte à votre situation, rapprochez-vous de la CIFD ou de votre bureau de contrôle des impôts.",
      },
    ],
  },
  {
    cat: "Confidentialité",
    icon: IconLockDot,
    items: [
      {
        q: "Mes questions sont-elles enregistrées ?",
        a: "Les échanges sont journalisés à des fins d'amélioration du service et d'évaluation de la qualité. Aucune donnée personnelle d'identification n'est collectée. Évitez de saisir vos numéros fiscaux ou informations personnelles dans le chat.",
      },
      {
        q: "Qui a accès aux conversations ?",
        a: "L'accès est limité aux administrateurs habilités de la DGI, dans le seul objectif d'améliorer la qualité du service. Les données ne sont pas partagées avec des tiers.",
      },
    ],
  },
  {
    cat: "Utilisation",
    icon: IconCompass,
    items: [
      {
        q: "L'assistant remplace-t-il un conseiller fiscal ?",
        a: "Non. L'assistant est un outil d'orientation et d'information. Il ne remplace pas l'avis d'un expert-comptable, d'un conseiller fiscal agréé ou d'un agent de la CIFD pour les situations complexes.",
      },
      {
        q: "L'accès est-il gratuit ?",
        a: "Oui, cet assistant est mis à disposition gratuitement par la DGI dans le cadre de sa mission de service public d'information fiscale.",
      },
      {
        q: "Y a-t-il une limite au nombre de questions ?",
        a: "Aucune limite fixe. L'assistant est disponible 24h/24, 7j/7 pour répondre à vos questions.",
      },
    ],
  },
];

const FAQ_AR: FaqSection[] = [
  {
    cat: "المساعد",
    icon: IconAssistant,
    items: [
      {
        q: "ما هو المساعد الجبائي للإدارة العامة للأداءات؟",
        a: "هو أداة إعلامية تتيحها الإدارة العامة للأداءات للإجابة على أسئلتكم الجبائية، بالاعتماد حصرًا على النصوص الرسمية: مجلة الضريبة، المنشورات المشتركة، المناشير والبطاقات الوثائقية.",
      },
      {
        q: "ما هي المواضيع التي يغطيها المساعد؟",
        a: "يغطي المساعد مجمل القانون الجبائي التونسي: الضريبة على الدخل، ضريبة الشركات، الأداء على القيمة المضافة، معاليم التسجيل، الخصم من المورد، الالتزامات التصريحية والنظام التقديري.",
      },
      {
        q: "هل يمكنني طرح الأسئلة باللغة العربية؟",
        a: "نعم. يفهم المساعد ويجيب باللغتين العربية والفرنسية، ويمكنكم التنقل بينهما في نفس الجلسة.",
      },
    ],
  },
  {
    cat: "المصداقية والمصادر",
    icon: IconShieldCheck,
    items: [
      {
        q: "هل الإجابات رسمية؟",
        a: "تُستخرج الإجابات حصرًا من الوثائق الرسمية للإدارة العامة للأداءات. كل إجابة مرفوقة بمصادرها: الوثيقة الأصلية والفقرة ومقتطف من النص. نشجعكم على التحقق من المصادر قبل اتخاذ أي قرار.",
      },
      {
        q: "ماذا أفعل إذا بدت الإجابة غير صحيحة؟",
        a: "ارجعوا دائمًا إلى المصادر المذكورة أسفل الإجابة. في حال وجود شك، تواصلوا مع مركز الإعلام الجبائي عن بعد للحصول على تأكيد رسمي. المساعد أداة توجيه لا رأي قانوني.",
      },
    ],
  },
  {
    cat: "الخصوصية",
    icon: IconLockDot,
    items: [
      {
        q: "هل يتم تسجيل أسئلتي؟",
        a: "تُحفظ المحادثات لأغراض تحسين الخدمة وتقييم جودة الإجابات. لا يتم جمع أي بيانات شخصية. تجنبوا إدخال أرقامكم الجبائية أو معلوماتكم الشخصية في المحادثة.",
      },
    ],
  },
  {
    cat: "الاستخدام",
    icon: IconCompass,
    items: [
      {
        q: "هل يعوض المساعد مستشارًا جبائيًا؟",
        a: "لا. المساعد أداة إعلامية وتوجيهية. لا يعوض رأي خبير محاسب أو مستشار جبائي مرخص أو عون من مركز الإعلام الجبائي في الحالات المعقدة.",
      },
      {
        q: "هل الخدمة مجانية؟",
        a: "نعم، المساعد متاح مجانًا من قِبل الإدارة العامة للأداءات في إطار خدمتها العمومية للإعلام الجبائي.",
      },
      {
        q: "هل هناك حد لعدد الأسئلة؟",
        a: "لا حد محدد. المساعد متاح على مدار الساعة طوال أيام الأسبوع.",
      },
    ],
  },
];

// ── Entry point ───────────────────────────────────────────────────────────────

export default function AidePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-paper" />}>
      <AideContent />
    </Suspense>
  );
}

// ── Main content ──────────────────────────────────────────────────────────────

function AideContent() {
  const searchParams = useSearchParams();
  const [lang, setLang] = useState<Lang>("fr");
  const isAr = lang === "ar";

  useEffect(() => {
    const l = searchParams.get("lang");
    if (l === "ar" || l === "fr") setLang(l);
  }, [searchParams]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir  = isAr ? "rtl" : "ltr";
  }, [lang, isAr]);

  const faq = isAr ? FAQ_AR : FAQ_FR;

  return (
    <div className="min-h-screen flex flex-col bg-paper">

      {/* ── Header ──────────────────────────────────────────────────────────── */}
      <header className="bg-paper border-b border-navy-900/10 sticky top-0 z-30">
        <div className="max-w-[1100px] mx-auto px-8 h-[72px] flex items-center justify-between gap-6">
          <a href="/" className="flex items-center" aria-label="DGI">
            <LogoDgiFull height={52} />
          </a>
          <div className="flex items-center gap-5">
            <div className="flex items-center gap-2">
              <button
                onClick={() => setLang("fr")}
                className={clsx("px-1.5 py-1 text-[13px] font-semibold transition-colors", lang === "fr" ? "text-navy-800" : "text-grey-500")}
              >
                FR
              </button>
              <span className="text-grey-400">·</span>
              <button
                onClick={() => setLang("ar")}
                className={clsx("px-1.5 py-1 text-[13px] font-semibold transition-colors", lang === "ar" ? "text-navy-800" : "text-grey-500")}
              >
                عربي
              </button>
            </div>
            <a
              href={`/chat?lang=${lang}`}
              className="inline-flex items-center gap-2 bg-navy-700 hover:bg-navy-600 text-white text-[13px] font-semibold rounded-lg px-4 py-2.5 transition-colors"
            >
              <MessageSquare size={13} strokeWidth={2} />
              {isAr ? "العودة للمحادثة" : "Retour au chat"}
            </a>
          </div>
        </div>
      </header>

      {/* ── Page title ───────────────────────────────────────────────────────── */}
      <section className="relative overflow-hidden border-b border-navy-900/10">
        <ColumnNavy
          size={700}
          className="absolute -right-32 -top-40 opacity-[0.04] pointer-events-none select-none"
        />
        <Colonnade tone="onPaper" className="absolute inset-x-0 bottom-0 h-7 w-full opacity-90" />
        <div className="relative z-10 max-w-[1100px] mx-auto px-8 py-16 md:py-20">
          <div className={clsx("flex items-center gap-3 mb-5", isAr && "flex-row-reverse")}>
            <div className="w-9 h-9 rounded-lg bg-navy-050 text-navy-700 flex items-center justify-center flex-shrink-0">
              <HelpCircle size={18} strokeWidth={1.7} />
            </div>
            <div className="eyebrow">{isAr ? "المساعدة" : "Centre d'aide"}</div>
          </div>
          <h1 className={clsx(
            "text-[40px] md:text-[52px] font-bold tracking-[-0.025em] text-navy-900 leading-[1.06] max-w-[640px]",
            isAr && "font-arabic",
          )}>
            {isAr ? "الأسئلة الشائعة" : "Aide & Questions fréquentes"}
          </h1>
          <p className={clsx("mt-4 text-[17px] leading-[1.65] text-grey-700 max-w-[540px]", isAr && "font-arabic")}>
            {isAr
              ? "إجابات على الأسئلة الأكثر شيوعًا حول استخدام المساعد الجبائي."
              : "Réponses aux questions les plus fréquentes sur l'utilisation de l'Assistant Fiscal DGI."}
          </p>
        </div>
      </section>

      {/* ── FAQ accordion ────────────────────────────────────────────────────── */}
      <main className="flex-1">
        <div className="max-w-[1100px] mx-auto px-8 py-16 flex flex-col gap-12">
          {faq.map((section) => (
            <FaqSectionBlock key={section.cat} section={section} isAr={isAr} />
          ))}
        </div>
      </main>

      {/* ── Contact banner ───────────────────────────────────────────────────── */}
      <ContactBanner isAr={isAr} lang={lang} />

      {/* ── Footer ───────────────────────────────────────────────────────────── */}
      <footer className="border-t border-navy-900/10 py-7">
        <div className="max-w-[1100px] mx-auto px-8 flex flex-wrap items-center justify-between gap-4">
          <LogoDgiFull height={40} />
          <p className="text-[12px] text-grey-500">
            {isAr
              ? `© ${new Date().getFullYear()} الجمهورية التونسية · الإدارة العامة للأداءات`
              : `© ${new Date().getFullYear()} République Tunisienne · Direction Générale des Impôts`}
          </p>
          <a href="/" className="text-[13px] text-grey-600 hover:text-navy-800 transition-colors">
            {isAr ? "الصفحة الرئيسية" : "Accueil"}
          </a>
        </div>
      </footer>

    </div>
  );
}

// ── FAQ section block ─────────────────────────────────────────────────────────

function FaqSectionBlock({ section, isAr }: { section: FaqSection; isAr: boolean }) {
  const SectionIcon = section.icon;
  return (
    <div>
      <div className={clsx("flex items-center gap-2.5 mb-5", isAr && "flex-row-reverse")}>
        <SectionIcon size={14} strokeWidth={1.9} className="text-gold-700" />
        <h2 className={clsx(
          "text-[12px] font-bold uppercase tracking-[0.15em] text-gold-700",
          isAr && "tracking-[0.04em] font-arabic",
        )}>
          {section.cat}
        </h2>
      </div>
      <div className="divide-y divide-navy-900/[0.07] border border-navy-900/[0.08] rounded-xl overflow-hidden bg-white shadow-1">
        {section.items.map((item) => (
          <AccordionItem key={item.q} q={item.q} a={item.a} isAr={isAr} />
        ))}
      </div>
    </div>
  );
}

// ── Accordion item ────────────────────────────────────────────────────────────

function AccordionItem({ q, a, isAr }: { q: string; a: string; isAr: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={clsx(
          "w-full flex items-center gap-4 px-6 py-5 hover:bg-navy-050/70 transition-colors",
          isAr ? "flex-row-reverse text-right" : "text-left",
        )}
      >
        <span className={clsx("flex-1 text-[15px] font-semibold text-navy-900 leading-[1.45]", isAr && "font-arabic")}>
          {q}
        </span>
        <ChevronDown
          size={16}
          strokeWidth={2}
          className={clsx(
            "flex-shrink-0 text-grey-400 transition-transform duration-200 ease-out",
            open && "rotate-180",
          )}
        />
      </button>
      {open && (
        <div className={clsx(
          "px-6 pb-6 pt-0.5 text-[14.5px] leading-[1.72] text-grey-700 border-t border-navy-900/[0.06]",
          isAr && "font-arabic text-right",
        )}>
          {a}
        </div>
      )}
    </div>
  );
}

// ── Contact banner ────────────────────────────────────────────────────────────

function ContactBanner({ isAr, lang }: { isAr: boolean; lang: Lang }) {
  return (
    <section className="relative overflow-hidden bg-navy-800 text-white">
      <ColumnWhite
        size={600}
        className="absolute -right-16 -bottom-24 opacity-[0.05] pointer-events-none select-none"
      />
      <Colonnade tone="onNavy" className="absolute inset-x-0 bottom-0 h-7 w-full opacity-90" />
      <div className="relative z-10 max-w-[1100px] mx-auto px-8 py-16 flex flex-col md:flex-row items-start md:items-center gap-10 justify-between">
        <div>
          <div className={clsx("eyebrow eyebrow-on-navy mb-3", isAr && "font-arabic")}>
            {isAr ? "تواصل معنا" : "Besoin d'aide supplémentaire ?"}
          </div>
          <h2 className={clsx("text-[28px] md:text-[32px] font-bold leading-[1.12] max-w-[480px]", isAr && "font-arabic")}>
            {isAr ? "مركز الإعلام الجبائي عن بعد" : "Centre d'Information Fiscale à Distance"}
          </h2>
          <p className={clsx("mt-3 text-[15px] text-white/75 max-w-[440px] leading-[1.65]", isAr && "font-arabic")}>
            {isAr
              ? "للأسئلة المعقدة أو الحالات الخاصة، يبقى أعوان مركز الإعلام الجبائي رهن إشارتكم."
              : "Pour les situations complexes ou spécifiques, les agents de la CIFD (Centre d'Information Fiscale à Distance) restent à votre disposition."}
          </p>
        </div>
        <div className="flex flex-col gap-3 flex-shrink-0 w-full md:w-auto">
          <div className={clsx(
            "flex items-center gap-4 bg-white/[0.07] border border-white/10 rounded-xl px-5 py-4",
            isAr && "flex-row-reverse",
          )}>
            <Phone size={18} strokeWidth={1.7} className="text-gold-300 flex-shrink-0" />
            <div className={isAr ? "text-right" : ""}>
              <p className="text-[11px] text-white/55 uppercase tracking-[0.12em] mb-0.5">
                {isAr ? "الهاتف" : "Téléphone"}
              </p>
              <p className="text-[18px] font-semibold text-white tabular-nums">81 100 400</p>
            </div>
          </div>
          <a
            href={`/chat?lang=${lang}`}
            className="inline-flex items-center justify-center gap-2 bg-white/[0.1] hover:bg-white/[0.18] border border-white/20 text-white font-semibold text-[14px] rounded-xl px-6 py-3.5 transition-colors"
          >
            <MessageSquare size={15} strokeWidth={2} />
            {isAr ? "العودة للمساعد" : "Retour à l'assistant"}
          </a>
        </div>
      </div>
    </section>
  );
}
