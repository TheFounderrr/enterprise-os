import type { Metadata } from "next";
import {
  ArrowRight, CalendarDays, ChartNoAxesCombined, CheckSquare, ClipboardCheck, Fingerprint,
  Github, KeyRound, Layers3, LockKeyhole, Network, PanelsTopLeft, ShieldCheck, Users, Zap,
} from "lucide-react";
import { ThemeSwitch } from "@/components/theme";
import { workspacePath } from "@/components/shell/navigation";
import { MenuLinks, MobileNav, RoleShowcase } from "@/components/landing/controls";
import { Devices } from "@/components/landing/preview";
import { FeatureExample } from "@/components/landing/examples";
import { FeatureArt } from "@/components/landing/illustrations";
import "@/components/landing/landing.css";

export const metadata: Metadata = {
  title: "Enterprise OS — People, projects and operations",
  description: "Explore Enterprise OS, an educational preview of a role-based workspace for teams, projects, tasks and leave.",
};

const repo = "https://github.com/TheFounderrr/enterprise-os";

const features = [
  [Users, "People & teams", "Find colleagues by name, department or role.", "people"],
  [Layers3, "Projects", "Track deadlines, status and progress across projects.", "projects"],
  [CheckSquare, "Tasks", "Assign work, set priorities and follow up on deadlines.", "tasks"],
  [ChartNoAxesCombined, "Analytics", "Compare planned work with completed tasks.", "analytics"],
  [Network, "Organization", "Map departments and reporting lines.", "structure"],
  [CalendarDays, "Leave & shifts", "Review leave requests and plan shifts.", "leave"],
] as const;

const security = [
  [KeyRound, "Role-based access", "The server checks each action against the signed-in user’s permissions."],
  [Layers3, "Tenant isolation", "Company-scoped queries keep records separate across organizations."],
  [Fingerprint, "Session management", "Sessions expire and are revoked on the server when you sign out."],
  [ShieldCheck, "CSRF protection", "Origin and token checks protect requests that change data."],
  [ClipboardCheck, "Audit events", "Security events record sign-ins, access denials and other sensitive actions."],
  [LockKeyhole, "Secure communication", "The hosted demo uses HTTPS and verifies the database server’s TLS certificate."],
] as const;

function Wordmark() {
  return <a className="lp-brand" href="#top"><span className="brand-mark" aria-hidden/>Enterprise OS</a>;
}

function Start() {
  return <a className="lp-action lp-primary" href={workspacePath}>Get Started <ArrowRight size={18} aria-hidden/></a>;
}

export default function LandingPage() {
  return <div className="landing" id="top" lang="en">
    <a href="#intro" className="lp-skip">Skip to content</a>
    <div className="lp-sky">
      <div className="lp-orbit" aria-hidden/>
      <header className="lp-header lp-width">
        <Wordmark/>
        <nav aria-label="Main"><MenuLinks/></nav>
        <div className="lp-tools">
          <a className="lp-git" href={repo}><Github size={18} aria-hidden/>GitHub</a>
          <ThemeSwitch english/>
          <a className="lp-action lp-login" href={workspacePath}>Sign in</a>
          <Start/>
          <MobileNav/>
        </div>
      </header>
      <main id="intro">
        <div className="lp-hero lp-width">
          <div className="lp-copy">
            <span className="lp-chip"><i/>Enterprise Platform</span>
            <h1>One platform.<br/>Your entire <em>enterprise.</em></h1>
            <p>Unify people, projects and operations in a secure, modern workspace for your organization.</p>
            <div className="lp-buttons">
              <Start/>
              <a className="lp-action" href="#product"><PanelsTopLeft size={18} aria-hidden/> Explore Platform</a>
            </div>
            <ul className="lp-benefits">
              <li><Zap aria-hidden/>Task tracking</li>
              <li><ShieldCheck aria-hidden/>Role-based access</li>
              <li><Layers3 aria-hidden/>One workspace</li>
            </ul>
          </div>
          <Devices/>
        </div>
        <section className="lp-features" id="features" aria-labelledby="features-title">
          <div className="lp-width">
            <div className="lp-heading">
              <p className="lp-kicker">What you get</p>
              <h2 id="features-title">A complete enterprise workspace</h2>
              <p>Bring everyday work, team planning and approvals into one place.</p>
            </div>
            <div className="lp-bento">
              <div className="lp-tile" aria-hidden><span className="brand-mark"/></div>
              {features.map(([Icon, name, description, art]) => <article key={art}>
                <span className="lp-symbol"><Icon size={23} aria-hidden/></span>
                <div><h3>{name}</h3><p>{description}</p></div>
                <FeatureArt kind={art}/>
                <FeatureExample kind={art} title={name}/>
              </article>)}
              <a className="lp-access" href="#security">
                <FeatureArt kind="security"/>
                <strong>Role-based access <ArrowRight size={17} aria-hidden/></strong>
                <span>Four roles with distinct permissions.</span>
              </a>
            </div>
          </div>
        </section>
        <section className="lp-product lp-section lp-width" id="product" aria-labelledby="product-title">
          <div className="lp-heading">
            <p className="lp-kicker">Product tour</p>
            <h2 id="product-title">One workspace, four perspectives</h2>
            <p>Explore each role with synthetic data. The workspace interface is in Russian.</p>
          </div>
          <RoleShowcase/>
        </section>
        <section className="lp-trust" id="security" aria-labelledby="security-title">
          <div className="lp-width lp-section">
            <div className="lp-heading">
              <p className="lp-kicker">Security</p>
              <h2 id="security-title">How Enterprise OS protects access</h2>
              <p>Access depends on who you are, which company you belong to and what your role allows.</p>
            </div>
            <div className="lp-protections">
              {security.map(([Icon, title, description]) => <article key={title}>
                <Icon aria-hidden/><h3>{title}</h3><p>{description}</p>
              </article>)}
            </div>
          </div>
        </section>
        <section className="lp-end lp-section lp-width" id="about" aria-labelledby="about-title">
          <p className="lp-kicker">About Enterprise OS</p>
          <h2 id="about-title">Explore Enterprise OS with your team.</h2>
          <p>This private educational preview lets you follow a project, assign tasks and review leave requests from different roles.</p>
          <Start/>
          <small>Invitation required · Use synthetic data only</small>
        </section>
      </main>
    </div>
    <footer className="lp-footer lp-width">
      <Wordmark/>
      <nav aria-label="Footer"><MenuLinks/></nav>
      <a href={repo}><Github size={16} aria-hidden/> GitHub</a>
      <a href={repo + "#readme"}>Documentation</a>
      <a className="lp-version" href={repo + "/releases/tag/v0.5.0-preview.1"}>v0.5.0-preview.1</a>
      <small>© 2026 Enterprise OS</small>
    </footer>
  </div>;
}
