export const STATUS_HE: Record<string, string> = {
  received: "התקבלה",
  planning: "בתכנון",
  awaiting_approval: "ממתינה לאישור",
  delegated: "הוקצתה",
  running: "בביצוע",
  validation: "באימות",
  review: "לבדיקה",
  completed: "הושלמה",
  failed: "נכשלה",
  cancelled: "בוטלה",
  blocked: "חסומה",
  paused: "מושהית",
  expired: "פג תוקף",
  queued: "בתור",
  done: "בוצע",
  dead: "נכשל סופית",
  pending: "ממתין",
  approved: "אושר",
  rejected: "נדחה",
  succeeded: "הצליח",
  draft: "טיוטה",
  tested: "נבדק",
  enabled: "פעיל",
  disabled: "כבוי",
  verified: "מאומת",
  stale: "מיושן",
  archived: "בארכיון",
  connected: "מחובר",
  not_connected: "לא מחובר",
  error: "תקלה",
  skipped: "דולג",
  closed: "נסגרה",
  auto_disabled: "הושבתה אוטומטית",
};

export type Tone = "neutral" | "primary" | "secondary" | "success" | "warning" | "danger";

export function statusTone(s: string): Tone {
  if (["completed", "done", "approved", "succeeded", "enabled", "verified", "connected"].includes(s)) return "success";
  if (["failed", "dead", "rejected", "blocked"].includes(s)) return "danger";
  if (["awaiting_approval", "pending", "review", "paused", "expired", "stale", "tested"].includes(s)) return "warning";
  if (["running", "delegated", "validation", "planning", "queued", "received"].includes(s)) return "primary";
  return "neutral";
}

export const ENGINE_HE: Record<string, string> = {
  core: "מרכז הפיקוד",
  business: "ניהול עסקים",
  software: "מפעל תוכנה",
  intelligence: "מחקר ומודיעין",
  cyber: "הגנה ואבטחה",
  simulation: "מעבדת סימולציות",
  opportunity: "צייד הזדמנויות",
};

export const PRIORITY_HE: Record<string, string> = { low: "נמוכה", normal: "רגילה", high: "גבוהה", urgent: "דחופה" };
export const RISK_HE: Record<string, string> = { low: "נמוך", medium: "בינוני", high: "גבוה", critical: "קריטי" };
export const ROLE_HE: Record<string, string> = { owner: "בעלים", admin: "מנהל", operator: "מפעיל", viewer: "צופה" };
export const CONF_HE: Record<string, string> = { high: "גבוהה", medium: "בינונית", low: "נמוכה" };
export const APPROVAL_KIND_HE: Record<string, string> = {
  plan: "אישור תוכנית",
  external_action: "פעולה חיצונית",
  deployment: "שחרור גרסה",
  spend: "הוצאה כספית",
};
export const KNOWLEDGE_KIND_HE: Record<string, string> = {
  verified: "ידע מאומת",
  project: "פרויקט",
  decision: "החלטה",
  lesson: "לקח",
  playbook: "Playbook",
  research_cache: "מטמון מחקר",
  agent_context: "הקשר לסוכן",
};
export const SENSITIVITY_HE: Record<string, string> = { public: "ציבורי", internal: "פנימי", confidential: "חסוי", restricted: "מוגבל" };
export const STAGE_HE: Record<string, string> = {
  discovery: "גילוי",
  evidence: "איסוף ראיות",
  problem_validation: "אימות בעיה",
  competition: "ניתוח תחרות",
  customer_fit: "התאמת לקוח",
  business_case: "מודל עסקי",
  simulation: "סימולציה",
  risk_review: "סקירת סיכונים",
  decision: "החלטה",
  build: "בנייה",
  launch: "השקה",
  archived: "בארכיון",
};
export const CRITERIA_HE: Record<string, string> = {
  demand: "ביקוש",
  profit: "רווחיות",
  ease: "קלות ביצוע",
  differentiation: "בידול",
  automation: "אוטומציה",
  risk: "סיכון (הפוך)",
};
export const ACTION_HE: Record<string, string> = {
  MissionCreated: "משימה נוצרה",
  "mission.status": "שינוי סטטוס משימה",
  MissionCompleted: "משימה הושלמה",
  PlanApproved: "תוכנית אושרה",
  TaskAssigned: "משימת-משנה הוקצתה",
  TaskStarted: "משימת-משנה התחילה",
  ArtifactCreated: "תוצר נוצר",
  ApprovalRequested: "התבקש אישור",
  ApprovalGranted: "אישור ניתן",
  "approval.rejected": "אישור נדחה",
  "approval.expired": "אישור פג תוקף",
  "approval.hash_mismatch": "אישור נכשל: hash לא תואם",
  CostLimitReached: "תקרת עלות הושגה",
  ValidationFailed: "אימות נכשל",
  WorkflowTriggered: "אוטומציה הופעלה",
  "workflow.enabled": "אוטומציה הופעלה לתזמון",
  "workflow.disabled": "אוטומציה כובתה",
  "workflow.auto_disabled": "אוטומציה כובתה אוטומטית",
  "workflow.updated": "אוטומציה עודכנה",
  "opportunities.extracted": "הזדמנויות חולצו",
  "opportunity.created": "הזדמנות נוצרה",
  "opportunity.updated": "הזדמנות עודכנה",
  "knowledge.ingested": "ידע נקלט",
  "knowledge.updated": "ידע עודכן",
  "simulation.saved": "סימולציה נשמרה",
  "agent.updated": "סוכן עודכן",
  "agent.test_run": "הרצת בדיקה לסוכן",
  "integration.tested": "אינטגרציה נבדקה",
  "settings.updated": "הגדרות עודכנו",
  "member.added": "חבר צוות נוסף",
  "user.registered": "משתמש נרשם",
  "auth.login": "התחברות",
  "auth.login_failed": "התחברות נכשלה",
  "audit.exported": "יומן ביקורת יוצא",
  "mission.audit_exported": "דוח ביקורת משימה יוצא",
  "access.denied": "גישה נדחתה",
  "killswitch.changed": "מתג חירום שונה",
  "retention.purged": "מחיקת נתונים לפי מדיניות שמירה",
  "lesson.learned": "המערכת למדה לקח",
  "lesson.reviewed": "לקח נבדק",
  "mission.feedback": "משוב על משימה",
  "integration.configured": "אינטגרציה הוגדרה",
  "integration.disconnected": "אינטגרציה נותקה",
  "integration.delivered": "התראה נשלחה לערוץ חיצוני",
  "integration.delivery_failed": "שליחת התראה נכשלה",
  "integration.action_executed": "פעולה חיצונית בוצעה",
  "integration.action_failed": "פעולה חיצונית נכשלה",
  "integration.action_blocked": "פעולה חיצונית נחסמה",
  "auth.mfa_challenge": "התבקש קוד אימות",
  "auth.mfa_failed": "קוד אימות שגוי",
  "auth.mfa_enabled": "אימות דו-שלבי הופעל",
  "auth.mfa_disabled": "אימות דו-שלבי כובה",
  "hook.created": "חיבור נכנס נוצר",
  "hook.updated": "חיבור נכנס עודכן",
  "hook.rotated": "טוקן חיבור נכנס הוחלף",
  "hook.deleted": "חיבור נכנס נמחק",
  "hook.received": "התקבל אירוע מבחוץ",
  "assistant.asked": "שאלה ל-Ask NEXUS",
  "auth.password_reset_requested": "התבקש איפוס סיסמה",
  "auth.password_reset": "סיסמה אופסה",
  "auth.password_changed": "סיסמה הוחלפה",
};

export const he = (map: Record<string, string>, k: string | null | undefined) => (k ? (map[k] ?? k) : "—");

const nf = new Intl.NumberFormat("he-IL", { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat("he-IL", { maximumFractionDigits: 2 });

export const num = (n: number | null | undefined) => (n == null ? "—" : nf.format(n));
export const num2 = (n: number | null | undefined) => (n == null ? "—" : nf2.format(n));
export const usd = (n: number | null | undefined, digits = 2) =>
  n == null
    ? "—"
    : `$${n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: n > 0 && n < 0.01 ? 4 : digits })}`;
export const ils = (n: number | null | undefined) => (n == null ? "—" : `₪${nf.format(n)}`);

export function when(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("he-IL", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function ago(iso: string | null | undefined): string {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "עכשיו";
  if (s < 3600) return `לפני ${Math.floor(s / 60)} ד׳`;
  if (s < 86400) return `לפני ${Math.floor(s / 3600)} ש׳`;
  return `לפני ${Math.floor(s / 86400)} ימים`;
}
