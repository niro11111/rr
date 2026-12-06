import Link from "next/link";
import { Icon, type IconName } from "@/components/icons";
import { LogoMark } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";

export const metadata = {
  title: "INSTINCT NEXUS — צוות AI שעובד בשבילך",
  description: "מחקר, הזדמנויות, סימולציות ואוטומציה לעסק שלך — כל תוצר עם מקורות, כל פעולה באישורך, כל עלות תחת תקרה.",
};

const ENGINES: [IconName, string, string][] = [
  ["research", "מחקר ומודיעין", "מחקר רשת עם מקורות, תאריכים ודירוג אמינות. עובדה, הסקה והנחה מופרדות."],
  ["radar", "רדאר הזדמנויות", "בעיות אמיתיות שאנשים מוכנים לשלם עליהן, עם ציון משוקלל וראיות."],
  ["simulation", "מעבדת סימולציות", "שלושה תרחישים, ניתוח רגישות ו-Monte Carlo לפני שמוציאים שקל."],
  ["business", "ניהול עסקים", "בדיקת הוצאות, השוואת ספקים וסיכומים, בלי מסקנות בלי נתונים."],
  ["software", "מפעל תוכנה", "תוכנית MVP, דרישות וסיכונים, ושער אישור לפני כל שחרור."],
  ["shield", "הגנה ואבטחה", "סקירה הגנתית ותוכנית תיקון מדורגת לפי סיכון אמיתי."],
];

const STEPS: [string, string][] = [
  ["כותבים מה צריך", "בשפה חופשית, כמו לעובד. NEXUS בוחר מנוע ובונה תוכנית עם משימות-משנה, תקציב וסיכונים."],
  ["מאשרים", "שום דבר לא רץ לפני שאישרת. האישור קשור לתוכן המדויק: שינוי בתוכנית מבטל אותו."],
  ["מקבלים תוצר", "דוח עם מקורות, ציון איכות ומה למדנו. אפשר לשמור לכספת הידע ולשאול עליו את Ask NEXUS."],
];

const SAFETY: [IconName, string, string][] = [
  ["approvals", "אישור אנושי", "פעולה חיצונית (שליחה, פרסום, הוצאה, שחרור) תמיד ממתינה לך."],
  ["billing", "תקרת עלות", "תקציב לכל משימה ולכל חודש, ומתג חירום שעוצר את כל ה-AI."],
  ["audit", "יומן ביקורת", "כל פעולה נרשמת ביומן שאי אפשר למחוק או לשנות."],
  ["shield", "אבטחה", "אימות דו-שלבי, הרשאות לפי תפקיד, גיבוי יומי וייצוא מלא של הנתונים."],
];

const PLANS: [string, string, string[], boolean][] = [
  ["Free", "להתחיל ולנסות", ["שימוש AI עד $5 בחודש", "עד 2 חברי צוות", "כל המנועים"], false],
  ["Pro", "לעסק שעובד עם זה כל יום", ["שימוש AI עד $100 בחודש", "עד 10 חברי צוות", "אינטגרציות ואוטומציות"], true],
  ["Business", "לצוותים וחברות", ["שימוש AI עד $1,000 בחודש", "עד 50 חברי צוות", "חובת 2FA וייצוא מלא"], false],
];

const FAQ: [string, string][] = [
  ["האם ה-AI יכול לעשות משהו בלי אישור?", "קריאה, ניתוח וטיוטות — כן, בתוך התקציב. כל פעולה שיוצאת החוצה או עולה כסף ממתינה לאישור מפורש שלך."],
  ["מה קורה לנתונים שלי?", "הם שלך. לא משמשים לאימון מודלים, אפשר לייצא הכול בכל רגע ולמחוק את החשבון בלחיצה."],
  ["כמה זה עולה בפועל?", "אתה קובע תקרה חודשית. כל קריאה ל-AI נמדדת ומוצגת לפי משימה, מנוע ומודל, וההוצאה נעצרת בתקרה."],
  ["צריך ידע טכני?", "לא. כותבים בעברית מה צריך, ומאשרים. ממשקים מתקדמים (Webhooks, n8n, GitHub) זמינים למי שרוצה."],
];

export default function WelcomePage() {
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-border bg-bg/85 pt-[env(safe-area-inset-top)] backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/welcome" className="flex items-center gap-2.5">
            <LogoMark size={32} />
            <span className="text-sm font-black tracking-wider">INSTINCT NEXUS</span>
          </Link>
          <nav className="flex items-center gap-2">
            <a href="#pricing" className="hidden px-3 py-1.5 text-sm text-muted hover:text-text sm:inline">
              מחירים
            </a>
            <a href="#faq" className="hidden px-3 py-1.5 text-sm text-muted hover:text-text sm:inline">
              שאלות
            </a>
            <ThemeToggle />
            <Link href="/login" className="rounded-lg px-3 py-1.5 text-sm text-muted hover:text-text">
              כניסה
            </Link>
            <Link href="/login?signup=1" className="rounded-lg bg-primary px-3 py-1.5 text-sm font-semibold text-on-primary hover:brightness-110">
              התחל בחינם
            </Link>
          </nav>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="relative overflow-hidden">
          <div className="pointer-events-none absolute inset-x-0 -top-40 mx-auto h-[32rem] w-[32rem] rounded-full bg-primary/15 blur-3xl" aria-hidden />
          <div className="relative mx-auto max-w-6xl px-4 pb-16 pt-16 text-center sm:px-6 sm:pt-24">
            <p className="mb-4 text-sm font-semibold text-primary">צוות AI לעסק שלך</p>
            <h1 className="mx-auto max-w-3xl text-4xl font-black leading-[1.15] tracking-tight sm:text-6xl">
              עבודה של צוות שלם.
              <br />
              <span className="bg-gradient-to-l from-primary to-secondary bg-clip-text text-transparent">השליטה נשארת אצלך.</span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-muted">
              מחקר, הזדמנויות, סימולציות ואוטומציה. כל תוצר עם מקורות, כל פעולה באישורך, כל עלות תחת תקרה.
            </p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <Link href="/login?signup=1" className="rounded-xl bg-primary px-6 py-3 font-semibold text-on-primary shadow-lg shadow-primary/20 hover:brightness-110">
                פתח חשבון בחינם
              </Link>
              <a href="#how" className="rounded-xl border border-border bg-surface px-6 py-3 font-semibold hover:border-primary/50">
                איך זה עובד
              </a>
            </div>
            <p className="mt-4 text-xs text-muted">בלי כרטיס אשראי · ממשק מלא בעברית</p>

            {/* Product preview */}
            <div className="mx-auto mt-14 max-w-4xl rounded-2xl border border-border bg-surface p-3 text-start shadow-2xl shadow-black/20">
              <div className="flex items-center gap-1.5 px-2 pb-3" aria-hidden>
                <span className="h-2.5 w-2.5 rounded-full bg-danger/60" />
                <span className="h-2.5 w-2.5 rounded-full bg-warning/60" />
                <span className="h-2.5 w-2.5 rounded-full bg-success/60" />
              </div>
              <div className="grid gap-3 rounded-xl bg-bg p-4 sm:grid-cols-3">
                {[
                  ["משימות פעילות", "4", "text-primary"],
                  ["ממתינים לאישור", "2", "text-warning"],
                  ["הוצאה החודש", "$12.40 / $100", "text-text"],
                ].map(([l, v, c]) => (
                  <div key={l} className="rounded-xl border border-border bg-surface p-4">
                    <div className="text-xs text-muted">{l}</div>
                    <div className={`mt-2 text-2xl font-bold tabular-nums ${c}`}>{v}</div>
                  </div>
                ))}
                <div className="rounded-xl border border-border bg-surface p-4 sm:col-span-2">
                  <div className="mb-3 text-sm font-semibold">משימות אחרונות</div>
                  {[
                    ["ניתוח שוק אוטומציה לעסקים קטנים", "הושלם", "text-success border-success/30 bg-success/10"],
                    ["השוואת 4 ספקי סליקה", "בביצוע", "text-primary border-primary/30 bg-primary/10"],
                    ["תוכנית MVP לאפליקציית תורים", "ממתין לאישור", "text-warning border-warning/30 bg-warning/10"],
                  ].map(([t, st, c]) => (
                    <div key={t} className="flex items-center justify-between gap-3 border-t border-border/60 py-2 text-sm first:border-0">
                      <span className="truncate">{t}</span>
                      <span className={`shrink-0 rounded-full border px-2 py-0.5 text-xs ${c}`}>{st}</span>
                    </div>
                  ))}
                </div>
                <div className="rounded-xl border border-primary/30 bg-primary/5 p-4">
                  <div className="flex items-center gap-2 text-sm font-semibold text-primary">
                    <Icon name="sparkles" size={16} /> Ask NEXUS
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-muted">״לפי המחירון שלך, Pro עולה 49 ש״ח לחודש ומתאים לעסקים עם 1–5 עובדים [K1].״</p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Engines */}
        <section className="border-t border-border bg-surface/50">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
            <h2 className="text-center text-3xl font-black tracking-tight">מנועים שעובדים יחד</h2>
            <p className="mx-auto mt-3 max-w-2xl text-center text-[17px] text-muted">כל מנוע הוא צוות סוכנים עם תפקידים, הרשאות ותקציב משלו.</p>
            <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {ENGINES.map(([icon, t, d]) => (
                <div key={t} className="rounded-2xl border border-border bg-surface p-6 transition hover:border-primary/40">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Icon name={icon} size={20} />
                  </span>
                  <h3 className="mt-4 font-bold">{t}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-muted">{d}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how" className="scroll-mt-16">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
            <h2 className="text-center text-3xl font-black tracking-tight">איך זה עובד</h2>
            <ol className="mt-12 grid gap-6 md:grid-cols-3">
              {STEPS.map(([t, d], i) => (
                <li key={t} className="relative rounded-2xl border border-border bg-surface p-6">
                  <span className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-primary to-secondary text-lg font-black text-on-primary">{i + 1}</span>
                  <h3 className="mt-4 text-lg font-bold">{t}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-muted">{d}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Safety */}
        <section className="border-y border-border bg-surface/50">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-20 sm:px-6 lg:grid-cols-[1fr_1.4fr] lg:items-center">
            <div>
              <h2 className="text-3xl font-black tracking-tight">AI שאפשר לסמוך עליו</h2>
              <p className="mt-4 text-[17px] leading-relaxed text-muted">NEXUS בנוי סביב עיקרון אחד: ה-AI עושה את העבודה, ואתה מחליט. בלי פעולות שקטות, בלי חשבונות מפתיעים.</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              {SAFETY.map(([icon, t, d]) => (
                <div key={t} className="flex gap-4 rounded-2xl border border-border bg-surface p-5">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-success/10 text-success">
                    <Icon name={icon} size={20} />
                  </span>
                  <div>
                    <h3 className="font-bold">{t}</h3>
                    <p className="mt-1 text-[15px] leading-relaxed text-muted">{d}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="scroll-mt-16">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
            <h2 className="text-center text-3xl font-black tracking-tight">תוכניות</h2>
            <p className="mx-auto mt-3 max-w-xl text-center text-[17px] text-muted">מתחילים בחינם. משדרגים כשזה משתלם.</p>
            <div className="mt-12 grid gap-5 md:grid-cols-3">
              {PLANS.map(([name, tag, items, featured]) => (
                <div key={name} className={`relative flex flex-col rounded-2xl border bg-surface p-7 ${featured ? "border-primary shadow-xl shadow-primary/10" : "border-border"}`}>
                  {featured && <span className="absolute -top-3 start-6 rounded-full bg-primary px-3 py-0.5 text-xs font-semibold text-on-primary">הכי פופולרי</span>}
                  <h3 className="text-xl font-black">{name}</h3>
                  <p className="mt-1 text-sm text-muted">{tag}</p>
                  <ul className="mt-6 flex-1 space-y-3 text-[15px]">
                    {items.map((it) => (
                      <li key={it} className="flex items-center gap-2.5">
                        <Icon name="approvals" size={17} className="shrink-0 text-success" />
                        {it}
                      </li>
                    ))}
                  </ul>
                  <Link
                    href="/login?signup=1"
                    className={`mt-8 rounded-xl px-4 py-2.5 text-center font-semibold ${featured ? "bg-primary text-on-primary hover:brightness-110" : "border border-border bg-surface2 hover:border-primary/50"}`}
                  >
                    {name === "Free" ? "התחל בחינם" : `בחר ${name}`}
                  </Link>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section id="faq" className="scroll-mt-16 border-t border-border bg-surface/50">
          <div className="mx-auto max-w-3xl px-4 py-20 sm:px-6">
            <h2 className="text-center text-3xl font-black tracking-tight">שאלות נפוצות</h2>
            <div className="mt-10 space-y-3">
              {FAQ.map(([q, a]) => (
                <details key={q} className="group rounded-2xl border border-border bg-surface px-5 py-4">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold">
                    {q}
                    <span className="text-muted transition group-open:rotate-45" aria-hidden>
                      +
                    </span>
                  </summary>
                  <p className="mt-3 text-[15px] leading-relaxed text-muted">{a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
          <div className="relative overflow-hidden rounded-3xl border border-primary/30 bg-surface p-10 text-center sm:p-14">
            <div className="pointer-events-none absolute -end-20 -top-20 h-72 w-72 rounded-full bg-secondary/20 blur-3xl" aria-hidden />
            <h2 className="relative text-3xl font-black tracking-tight">המשימה הראשונה שלך במרחק דקה</h2>
            <p className="relative mx-auto mt-3 max-w-xl text-[17px] text-muted">פותחים חשבון, כותבים מה צריך, ומאשרים את התוכנית.</p>
            <Link href="/login?signup=1" className="relative mt-8 inline-block rounded-xl bg-primary px-7 py-3 font-semibold text-on-primary hover:brightness-110">
              פתח חשבון בחינם
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-muted sm:px-6">
          <span className="flex items-center gap-2">
            <LogoMark size={22} /> INSTINCT NEXUS
          </span>
          <nav className="flex gap-5">
            <Link href="/terms" className="hover:text-text">
              תנאי שימוש
            </Link>
            <Link href="/privacy" className="hover:text-text">
              פרטיות
            </Link>
            <Link href="/accessibility" className="hover:text-text">
              נגישות
            </Link>
            <Link href="/login" className="hover:text-text">
              כניסה
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
