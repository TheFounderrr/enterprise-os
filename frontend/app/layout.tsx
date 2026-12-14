import type { Metadata } from "next";
import "./style.css";
import "./professional.css";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "Enterprise OS v0.5.0-preview.1", description: "Управление компанией" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ru" suppressHydrationWarning><body>{children}</body></html>;
}
