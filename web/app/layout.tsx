import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AskSheet: ask your data, get answers",
  description: "An open-source AI data analyst. Upload Excel or CSV, ask in plain English, get charts and clear answers.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
