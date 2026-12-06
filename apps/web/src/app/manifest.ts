import type { MetadataRoute } from "next";

// Lets people add NEXUS to their phone's home screen and open it full-screen like an app.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "INSTINCT NEXUS",
    short_name: "NEXUS",
    description: "סביבת עבודה מבוססת AI: משימות, מחקר, הזדמנויות ואוטומציה, תחת אישור ובקרה.",
    lang: "he",
    dir: "rtl",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#0b1220",
    theme_color: "#0b1220",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
