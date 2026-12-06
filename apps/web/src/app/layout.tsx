import type { Metadata, Viewport } from "next";
import { Rubik } from "next/font/google";
import "./globals.css";

// Self-hosted at build time (no request to Google from the browser). Rubik covers Hebrew and Latin.
const rubik = Rubik({ subsets: ["hebrew", "latin"], display: "swap", variable: "--font-rubik" });

export const metadata: Metadata = {
  title: { default: "INSTINCT NEXUS", template: "%s · INSTINCT NEXUS" },
  description: "סביבת עבודה מבוססת AI לניהול משימות, מחקר, הזדמנויות, סימולציות ואוטומציות — עם אישורים, תקציב וביקורת.",
  applicationName: "INSTINCT NEXUS",
  appleWebApp: { capable: true, title: "NEXUS", statusBarStyle: "black-translucent" },
  formatDetection: { telephone: false },
  openGraph: {
    title: "INSTINCT NEXUS",
    description: "צוות AI שעובד בשבילך — תחת אישור, תקציב ובקרה.",
    type: "website",
    locale: "he_IL",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0b1220" },
    { media: "(prefers-color-scheme: light)", color: "#f4f6fa" },
  ],
};

// Runs before first paint so the page never flashes the wrong theme. "system" follows the OS.
const THEME_INIT = `try{var t=localStorage.getItem("nexus-theme")||"system";var d=t==="system"?(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"):t;document.documentElement.dataset.theme=d}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="he" dir="rtl" className={`${rubik.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
      </head>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
