import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import { apiFetch } from "../../api/client";
import type { SignupOptions } from "../../api/types";
import { Badge } from "../../components/Badge";
import { BrandMark } from "../../components/BrandMark";

/** Whether this server offers open sign-up (ADR-37): `undefined` until it answers, and `false`
 *  if asking fails, so a server without the setting never shows a form it would refuse. */
export function useOpenSignup(): boolean | undefined {
  const { data, isError } = useQuery({
    queryKey: ["auth", "signup-options"],
    queryFn: () => apiFetch<SignupOptions>("/auth/signup-options"),
    staleTime: Infinity,
    retry: false,
  });
  if (isError) return false;
  return data?.open_signup;
}

/** The two-panel frame of the Sign in board: on the left, a short replay of what the product does
 *  (two requirements read, the clash found, a person left to decide); the form on the right. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-layout">
      <aside className="auth-art" aria-hidden="true">
        <div className="auth-brand">
          <BrandMark variant="full" className="auth-brand-full" />
        </div>
        <AnalysisDemo />
        <div>
          <p className="auth-tagline">
            Every requirement your team writes, checked against everything you already agreed.
          </p>
          <p className="auth-caption">The analysis suggests. Your team decides.</p>
        </div>
      </aside>
      <main className="auth-panel">
        <div className="auth-form">
          <div className="auth-brand auth-brand-compact">
            <BrandMark variant="icon" size={28} />
            <span>CohereSpace</span>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}

function AnalysisDemo() {
  return (
    <div className="pair-demo">
      <article className="pair-card pair-a">
        <header>
          <span className="mono">REQ-014</span>
          <Badge tone="approved">Approved v2</Badge>
        </header>
        <p>
          A signed-in session shall stay open for <mark>30 minutes</mark> without activity.
        </p>
      </article>
      <div className="pair-link">
        <span className="pair-verdict">
          <Badge tone="conflict">Conflicting</Badge>
          <span className="confidence-text">92% confidence</span>
          <Badge tone="ai">AI analysis</Badge>
        </span>
      </div>
      <article className="pair-card pair-b">
        <header>
          <span className="mono">REQ-031</span>
          <Badge tone="proposed">Proposed</Badge>
        </header>
        <p>
          The banking app shall sign the user out after <mark>5 minutes</mark> of inactivity.
        </p>
      </article>
    </div>
  );
}

/** "Sign in | Create account | Join with a code" switch shared by the account screens (links,
 *  not ARIA tabs: each is its own page with its own URL). "Create account" appears only when the
 *  server has open sign-up on. */
export function AuthSwitch() {
  const openSignup = useOpenSignup();
  return (
    <nav className="tab-list auth-switch" aria-label="Account">
      <NavLink to="/login" className="tab">
        Sign in
      </NavLink>
      {openSignup && (
        <NavLink to="/register" className="tab">
          Create account
        </NavLink>
      )}
      <NavLink to="/signup" className="tab">
        Join with a code
      </NavLink>
    </nav>
  );
}
