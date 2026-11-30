import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";
import { SiteAnalytics } from "../components/SiteAnalytics";

export const metadata: Metadata = {
  title: "Polymarket arbitrage scanner",
  description:
    "Live, read-only Polymarket data: YES + NO arbitrage checks, whale trades, signals and market lists.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">
        <Providers>{children}</Providers>
        <SiteAnalytics />
      </body>
    </html>
  );
}
