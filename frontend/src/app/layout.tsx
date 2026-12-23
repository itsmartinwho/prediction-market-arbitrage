import type { Metadata, Viewport } from "next";
import { Archivo, Rozha_One } from "next/font/google";
import { SiteAnalytics } from "../components/SiteAnalytics";
import "./globals.css";
import { Providers } from "./providers";

const text = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--text" });
const figure = Rozha_One({ subsets: ["latin"], weight: "400", variable: "--figure" });

export const metadata: Metadata = {
  metadataBase: new URL("https://prediction-market-arbitrage.vercel.app"),
  title: "Prediction Market Arbitrage",
  description: "Bets on Polymarket and Kalshi that pay whatever happens, live.",
};

export const viewport: Viewport = { themeColor: "#e9eef0" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${text.variable} ${figure.variable}`}>
      <body>
        <Providers>{children}</Providers>
        <SiteAnalytics />
      </body>
    </html>
  );
}
