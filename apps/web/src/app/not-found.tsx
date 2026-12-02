import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 text-center">
      <div className="text-5xl font-black text-primary">404</div>
      <p className="text-muted">הדף לא נמצא.</p>
      <Link href="/" className="rounded-lg bg-surface2 px-4 py-2 text-sm hover:text-primary">
        חזרה למרכז הפיקוד
      </Link>
    </div>
  );
}
