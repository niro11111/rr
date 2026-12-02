import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "INSTINCT NEXUS", template: "%s · INSTINCT NEXUS" },
  description: "סביבת עבודה מבוססת AI לניהול משימות, מחקר, הזדמנויות, סימולציות ואוטומציות — עם אישורים, תקציב וביקורת.",
};

export const viewport: Viewport = { themeColor: "#0B1220" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="he" dir="rtl" className="h-full antialiased">
      <body className="min-h-full">{children}</body>
    </html>
  );
}
