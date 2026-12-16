import type { Metadata } from "next";
import { headers } from "next/headers";
import localFont from "next/font/local";
import { HostedDemoProvider } from "@/components/hosted-demo";
import { ThemeProvider } from "@/components/theme";
import "./foundation/tokens.css";
import "./style.css";
import "./professional.css";
import "./foundation/components.css";
import "../components/library/shared.css";
import "../components/library/controls.css";
import "../components/shell/shell.css";

export const dynamic = "force-dynamic";

const geist = localFont({
  src: "./foundation/Geist-Variable.woff2",
  weight: "100 900",
  variable: "--geist",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Enterprise OS v0.5.0-preview.1",
  description: "Управление компанией",
  icons: { icon: { url: "/register.svg", type: "image/svg+xml", sizes: "any" } },
};

// Static text only. Resolve the existing preference before the body can paint.
const bootstrap = `(() => {
  function forwardIdentityLink() {
    if (location.pathname !== '/' || !location.hash) return;
    const fragment = new URLSearchParams(location.hash.slice(1));
    if (fragment.get('invite') || fragment.get('reset')) {
      location.replace('/workspace' + location.hash);
    }
  }
  forwardIdentityLink();
  window.addEventListener('hashchange', forwardIdentityLink);
  let mode = 'dark';
  try {
    const saved = localStorage.getItem('enterprise-theme');
    if (saved === 'light' || saved === 'system') mode = saved;
  } catch {}
  const root = document.documentElement;
  root.dataset.themeMode = mode;
  root.dataset.theme = mode === 'system'
    ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : mode;
})();`;

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const policy = (await headers()).get("content-security-policy");
  const nonce = policy?.match(/'nonce-([^']+)'/)?.[1];
  return <html lang="ru" className={geist.variable} suppressHydrationWarning>
    <head><script id="enterprise-theme-init" nonce={nonce}>{bootstrap}</script></head>
    <body>
      <HostedDemoProvider enabled={process.env.DEMO_PROXY === "1"}>
        <ThemeProvider>{children}</ThemeProvider>
      </HostedDemoProvider>
    </body>
  </html>;
}
