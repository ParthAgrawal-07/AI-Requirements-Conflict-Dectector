import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useAuth } from "../../app/auth";
import { Button } from "../../components/Button";
import { AuthLayout, AuthSwitch, useOpenSignup } from "./AuthLayout";

// Only ever return to a path inside this app. "//host" and "/\host" are read as another site
// (react-router GHSA-wrjc-x8rr-h8h6), and history state is not ours alone to write.
function inAppPath(value: unknown): string {
  if (typeof value !== "string") return "/";
  const safe = value.startsWith("/") && !value.startsWith("//") && !value.includes("\\");
  return safe ? value : "/";
}

/** Sign in (US-19). One generic message for a wrong e-mail or password, as the API gives. */
export function LoginPage() {
  const { login, expired } = useAuth();
  const openSignup = useOpenSignup();
  const navigate = useNavigate();
  const location = useLocation();
  const returnTo = inAppPath((location.state as { from?: unknown } | null)?.from);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(email.trim(), password);
      navigate(returnTo, { replace: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Sign-in failed. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout>
      <h1>Welcome back</h1>
      <p className="muted">Sign in to your workspace.</p>
      <AuthSwitch />
      {expired && !error && (
        <p className="form-error" role="status">
          Your session ended. Sign in again to continue.
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <form onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="login-email">Work email</label>
          <input
            id="login-email"
            className="input"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        <Button type="submit" variant="primary" className="btn-block" loading={busy}>
          Sign in
        </Button>
      </form>
      {openSignup ? (
        <p className="muted auth-footnote">
          New here? <Link to="/register">Create an account</Link> for your organisation, or{" "}
          <Link to="/signup">use a join code</Link> to join your team.
        </p>
      ) : (
        <p className="muted auth-footnote">
          New here? You need a join code from your project manager.{" "}
          <Link to="/signup">Use a code</Link>
        </p>
      )}
    </AuthLayout>
  );
}
