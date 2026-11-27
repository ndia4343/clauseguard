import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ClauseGuard | Commercial Construction & Solar Subcontract Risk Platform",
  description: "Automated tender audit, FAISS contract chunking, DuckDB rate card margin analysis, and Resend executive risk briefs for commercial construction & solar EPC contractors.",
  keywords: [
    "commercial construction subcontract",
    "solar EPC contract risk",
    "liquidated damages analysis",
    "pay when paid clause detection",
    "tender rate card margin audit",
    "contract procurement review"
  ]
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased bg-[#090d16] text-slate-100 min-h-screen flex flex-col font-sans selection:bg-amber-500 selection:text-slate-950">
        {children}
      </body>
    </html>
  );
}
