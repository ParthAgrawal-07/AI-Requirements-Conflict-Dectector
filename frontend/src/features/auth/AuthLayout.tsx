import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { Badge } from "../../components/Badge";
import { BrandMark } from "../../components/BrandMark";

/** The two-panel frame of the Sign in board: on the left, a short replay of what the product does
 *  (two requirements read, the clash found, a person left to decide); the form on the right. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-layout">
      <aside className="auth-art" aria-hidden="true">
        <div className="auth-brand">
          <BrandMark size={28} />
          Requirements Conflict Detector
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
            <BrandMark />
            Requirements Conflict Detector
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

/** "Sign in | Join with a code" switch shared by both screens (links, not ARIA tabs:
 *  each is its own page with its own URL). */
export function AuthSwitch() {
  return (
    <nav className="tab-list auth-switch" aria-label="Account">
      <NavLink to="/login" className="tab">
        Sign in
      </NavLink>
      <NavLink to="/signup" className="tab">
        Join with a code
      </NavLink>
    </nav>
  );
}
