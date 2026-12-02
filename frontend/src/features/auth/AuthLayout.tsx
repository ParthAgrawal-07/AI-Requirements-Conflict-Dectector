import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import { apiFetch } from "../../api/client";
import type { SignupOptions } from "../../api/types";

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

/** The two-panel frame of the Sign in board: a static map on paper, the form on the right. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-layout">
      <aside className="auth-art grid-paper" aria-hidden="true">
        <div className="auth-brand">
          <span className="logo">RCD</span>
          <strong>Requirements Conflict Detector</strong>
        </div>
        <svg viewBox="0 0 460 300" width="100%" role="presentation">
          <g fontFamily="var(--font-mono)" fontSize="12">
            <line x1="90" y1="50" x2="230" y2="150" stroke="var(--ink)" strokeWidth="1.5" />
            <line x1="90" y1="50" x2="100" y2="240" stroke="var(--ink)" strokeWidth="1.5" />
            <line x1="230" y1="150" x2="100" y2="240" stroke="var(--line-strong)" strokeWidth="1.5" />
            <line x1="230" y1="150" x2="380" y2="70" stroke="var(--conflict)" strokeWidth="2.5" />
            <line x1="230" y1="150" x2="370" y2="260" stroke="var(--ink)" strokeDasharray="2 4" />
            <circle cx="305" cy="110" r="10" fill="var(--paper-raised)" stroke="var(--conflict)" strokeWidth="2" />
            <text x="299" y="114" fill="var(--conflict)">✕</text>
            <text x="320" y="140" fill="var(--conflict)">conflict</text>
            <text x="270" y="220" fill="var(--ink-soft)">depends on</text>
            {[
              [40, 35, "REQ-002", false],
              [180, 136, "REQ-014", false],
              [330, 56, "REQ-031", true],
              [50, 226, "REQ-009", false],
              [320, 246, "REQ-040", true],
            ].map(([x, y, label, dashed]) => (
              <g key={String(label)}>
                <rect
                  x={Number(x)}
                  y={Number(y)}
                  width="100"
                  height="30"
                  rx="4"
                  fill="var(--paper-raised)"
                  stroke={dashed ? "var(--conflict)" : "var(--ink)"}
                  strokeDasharray={dashed ? "4 3" : undefined}
                />
                <text x={Number(x) + 18} y={Number(y) + 19} fill="var(--ink)">
                  {String(label)}
                </text>
              </g>
            ))}
          </g>
        </svg>
        <p className="auth-tagline">
          Every requirement your team writes, checked against everything you already agreed.
        </p>
      </aside>
      <main className="auth-panel">
        <div className="auth-form">{children}</div>
      </main>
    </div>
  );
}

/** "Sign in | Create account | Join with a code" switch shared by the account screens (links,
 *  not ARIA tabs: each is its own page with its own URL). "Create account" appears only when the
 *  server has open sign-up on. */
export function AuthSwitch() {
  const openSignup = useOpenSignup();
  return (
    <nav className="tab-list" aria-label="Account">
      <NavLink to="/login" className="tab" style={({ isActive }) => tabStyle(isActive)}>
        Sign in
      </NavLink>
      {openSignup && (
        <NavLink to="/register" className="tab" style={({ isActive }) => tabStyle(isActive)}>
          Create account
        </NavLink>
      )}
            <NavLink to="/signup" className="tab" style={({ isActive }) => tabStyle(isActive)}>
        Join with a code
      </NavLink>
    </nav>
  );
}

function tabStyle(active: boolean) {
  return {
    flex: 1,
    textAlign: "center" as const,
    textDecoration: "none",
    color: active ? "var(--ink)" : "var(--ink-soft)",
    borderBottomColor: active ? "var(--ink)" : "transparent",
  };
}
