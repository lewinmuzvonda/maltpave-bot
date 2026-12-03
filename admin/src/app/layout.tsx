import type { Metadata, Viewport } from "next";
import { Exo, JetBrains_Mono, Public_Sans } from "next/font/google";
import "./globals.css";

const exo = Exo({ subsets: ["latin"], weight: ["600", "700", "800"], variable: "--font-exo", display: "swap" });
const publicSans = Public_Sans({ subsets: ["latin"], variable: "--font-public-sans", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], weight: ["500", "700"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Maltpave · WhatsApp desk", template: "%s · Maltpave" },
  description: "Maltpave WhatsApp desk: conversations, leads and bot settings.",
  robots: { index: false, follow: false },
  icons: { icon: "/brand/favicon.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#00053d",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${exo.variable} ${publicSans.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
