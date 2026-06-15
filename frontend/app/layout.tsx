import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Eluno LensOps | AI Operations Command Center",
  description:
    "AI-assisted eyewear order orchestration, inventory intelligence, TAT forecasting, and SLA risk prediction.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
