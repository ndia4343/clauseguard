import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ClauseGuard | Commercial & Fit-Out Contract Risk Control",
  description:
    "Everyday commercial risk and contract control engine for global commercial builders, interior fit-out studios, estimators, and quantity surveyors across FIDIC, JCT, NEC, AIA, and bespoke contracts.",
  keywords: [
    "commercial construction risk",
    "interior fit-out contract audit",
    "liquidated damages cap",
    "pay when paid trap detection",
    "schedule of values overbilling audit",
    "change order OH&P markup control",
    "ACORD 25 COI compliance",
    "commercial contract redlining"
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased bg-[#F7F5F2] text-[#1E2022] min-h-screen flex flex-col font-sans selection:bg-[#C69320] selection:text-white">
        {children}
      </body>
    </html>
  );
}
