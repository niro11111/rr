# INSTINCT NEXUS

**סביבת עבודה מבוססת AI לניהול משימות, מחקר, הזדמנויות עסקיות, סימולציות ואוטומציות — עם אישור אנושי, תקרות תקציב ויומן ביקורת מלא.**

An AI operating environment: you give a goal in plain language, NEXUS plans it into sub-tasks, assigns specialist agents, asks for your approval, executes within a hard budget, validates quality, and delivers a sourced report. Every action that leaves the system requires a human approval bound to the exact payload.

---

## מה יש במערכת · What's inside

| מודול | מה הוא עושה |
|---|---|
| **מרכז הפיקוד** (Command Center) | KPIs, דופק מנועים, פעילות, תור אישורים, התראות ויומן פעילות |
| **משימות** (Missions) | פקודה בשפה חופשית → תוכנית → אישור → ביצוע מבוקר-תקציב → אימות איכות → דוח. השהיה/המשך/ביטול/תכנון מחדש, ייצוא דוח ביקורת |
| **מרכז אישורים** | אישור קשור ל-SHA-256 של התוכן המדויק; הרשאה מינימלית לפי סוג פעולה; פקיעת תוקף |
| **מחקר ומודיעין** | מחקר רשת עם מקורות, תאריכי גישה ודירוג אמינות A–D; הפרדה בין עובדה/הסקה/הנחה/ספקולציה |
| **רדאר הזדמנויות** | צייד הזדמנויות evidence-first, ציון משוקלל 100 נק׳, צנרת שלבים ורשימת אימות |
| **מעבדת סימולציות** | 3 תרחישים, ניתוח רגישות (tornado), Monte Carlo 1,000 הרצות |
| **כספת ידע** | העלאת מסמכים (PDF/MD/CSV/…), גרסאות, רגישות, תאריך רענון וסימון ידע מיושן |
| **מרכז סוכנים** | ~54 תפקידים, allowlist כלים, גרסאות prompt, הרצת בדיקה |
| **AutoFlow** | אוטומציות מתוזמנות עם dry-run חובה, מגבלת ניסיונות, כיבוי אוטומטי אחרי 3 כשלונות |
| **ביקורת ועלויות** | יומן append-only, ייצוא CSV, עלויות לפי מודל/מנוע/משימה |
| **מנועים** | ניהול עסקים, מפעל תוכנה (שער שחרור גרסה), הגנה ואבטחה (מחשבון סיכון) |
| **מנועי מוצר** | 10 מוצרים (Revenue Detective, TenderPilot, SiteProof, Contract Sentinel, SupplySense, KnowHow Vault, Churn Rescue, SupplyShield, ClaimPilot, Local Empire) — טופס מובנה → משימה עם תוכנית לאישור |
| **פקודה חופשית** | ניתוב טקסט חופשי למנוע/פקודה מוכנה/מוצר ומילוי טיוטה — בלי עלות AI |
| **Nexus Pulse** | 9 מדדי הצלחה, שימוש לפי מודל/מנוע, שגיאות וזמני תגובה, תחזית תקציב, אירועי אבטחה, דוחות תקלה ומתג חירום |
| **סיכום שבועי** | מה הושלם / נתקע / נלמד / עלות / המלצות — נשמר כתוצר עם גרסאות והשוואה ביניהן |
| **למידה מתמשכת** | לקחים מבדיקות איכות, מתוכניות שנדחו ומדירוג משימות — מוזרקים לכל משימה הבאה באותו מנוע; לקחי מכונה ממתינים לאישור |
| **עדכונים אוטומטיים** | תהליכי מערכת פעילים מהיום הראשון: רענון ידע, מעקב עלויות, בדיקת חיבורים כל 6 שעות, תקציר למידה יומי, סיכום שבועי שנשלח לערוצים; Dependabot שבועי לתלויות |
| **אינטגרציות** | Webhook, n8n, Slack, Telegram, Email (SMTP), GitHub — התראות לערוצים חיצוניים ופעולות יוצאות באישור אנושי בלבד; חיבורים נכנסים (Webhooks) שיוצרים משימות, ידע או התראות |
| **Ask NEXUS** | עוזר AI שעונה מתוך כספת הידע ודוחות המשימות שלך עם ציטוט לכל טענה, חיפוש רשת אופציונלי, והצעת משימה בלחיצה (התוכנית עדיין באישור) |
| **אימות דו-שלבי** | TOTP עם QR לאפליקציית אימות + קודי שחזור חד-פעמיים; בעלים יכול לחייב לכל הצוות; איפוס סיסמה במייל |
| **חשבון ונתונים** | אימות מייל, ניהול צוות והעברת בעלות, ייצוא מלא של הנתונים (JSON), מחיקת חשבון |
| **חיוב ומנוי** | Stripe Checkout + פורטל לקוח + Webhooks חתומים; תוכניות Free/Pro/Business עם תקרת AI וגודל צוות |
| **עיצוב וחוויה** | דף נחיתה ציבורי (`/welcome`) עם מחירים ושאלות נפוצות, מצב בהיר/כהה/לפי המערכת, גופן Rubik, אייקונים אחידים, חלונות אישור למחיקה, מותאם לנייד (RTL) |
| **מוכן לייצור** | HTTPS אוטומטי (Caddy), גיבוי יומי מאומת + שחזור, ניטור שגיאות (Sentry), בדיקת עומס, דפי תנאי שימוש ופרטיות |

Launch checklist (what is done, what needs you): [`docs/market-readiness.md`](docs/market-readiness.md). Architecture, policies and runbooks: see [`docs/`](docs/). MVP status, roadmap, risk register and KPIs: [`docs/roadmap.md`](docs/roadmap.md).

## הרצה מהירה · Quick start

### Docker (recommended)

```bash
cp .env.example .env          # set NEXUS_JWT_SECRET; add ANTHROPIC_API_KEY for live AI
docker compose up --build
# open http://localhost:3000 and register — the first user becomes the workspace owner
```

Services: `db` (Postgres 16) · `api` (FastAPI :8000) · `worker` (job queue + scheduler) · `web` (Next.js :3000).

Production with HTTPS and daily backups: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build` (see [`docs/runbooks/operations.md`](docs/runbooks/operations.md)).

### Local development

```bash
# API (Python 3.13 + uv). Without NEXUS_DATABASE_URL it uses SQLite.
cd apps/api
uv sync
uv run uvicorn nexus.main:app --reload --port 8000      # runs an in-process worker in dev

# Web (Node 22)
cd apps/web
npm install
npm run dev                                              # http://localhost:3000
```

### Tests

```bash
cd apps/api && uv run ruff check . && uv run pytest -q              # 39 tests incl. the 10 acceptance tests
NEXUS_TEST_DATABASE_URL=postgresql+psycopg://… uv run pytest -q     # same suite on Postgres
cd apps/web && npm run lint && npm run typecheck && npm run build
```

## מצב AI · AI mode

* **Live:** set `ANTHROPIC_API_KEY` on the API and worker. Complex reasoning uses the high tier (`NEXUS_MODEL_HIGH`), routine work the low tier (`NEXUS_MODEL_LOW`). Research uses server-side web search with citations.
* **Demo (no key):** a deterministic offline provider produces clearly labeled sample output so the whole flow can be explored. It never invents sources.

## Security in one paragraph

JWT session in an httpOnly cookie (or bearer token), RBAC (owner › admin › operator › viewer), strict per-workspace isolation (cross-workspace reads return 404), append-only audit log enforced at the ORM layer, secrets never returned by the API, rate limiting on auth and mission creation, CSRF content-type guard, security headers, untrusted content wrapped and isolated from instructions (prompt-injection defense), hard budget stops and step/time limits on every mission, and no external action without a human approval bound to its payload hash. Details: [`docs/policies.md`](docs/policies.md).
