import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useAuth } from "../../app/auth";
import { Button } from "../../components/Button";
import { AuthLayout, AuthSwitch, useOpenSignup } from "./AuthLayout";
import { Field } from "./Field";

/**
 * Open sign-up (ADR-37): a new organisation creates an account together with its own workspace,
 * and becomes its Owner. Step 1 of 2: this form only sends a verification link; the account is
 * created when the link is opened (VerifyEmailPage). The answer is the same whether or not the
 * address already has an account, so this screen always says "check your inbox". Shown only when the server has OPEN_SIGNUP_ENABLED on; otherwise the
 * page points to sign-in and join codes. People joining an existing team use a join code.
 */
export function CreateAccountPage() {
  const { register } = useAuth();
  const openSignup = useOpenSignup();
  const [form, setForm] = useState({ workspace_name: "", full_name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<{ email: string; hours: number } | null>(null);

  const update = (name: keyof typeof form) => (value: string) =>
    setForm((current) => ({ ...current, [name]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setFieldErrors({});
    setBusy(true);
    try {
      const email = form.email.trim();
      const result = await register({
        ...form,
        email,
        full_name: form.full_name.trim(),
        workspace_name: form.workspace_name.trim(),
      });
      setSent({ email, hours: result.expires_in_hours });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        setFieldErrors(caught.fieldErrors);
      } else {
        setError("Sign-up failed. Try again.");
      }
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <AuthLayout>
        <h1>Check your inbox</h1>
        <p role="status">
          We sent a link to <strong>{sent.email}</strong>. Open it to confirm your address and
          finish creating your account and workspace. It works once and expires in {sent.hours}{" "}
          hours.
        </p>
        <p className="muted">
          No e-mail after a few minutes? Check your spam folder, or{" "}
          <button type="button" className="link-button" onClick={() => setSent(null)}>
            go back and try again
          </button>
          .
        </p>
      </AuthLayout>
    );
  }

  if (openSignup === undefined) {
    return (
      <AuthLayout>
        <h1>Create an account</h1>
        <p className="muted" role="status">
          Loading…
        </p>
      </AuthLayout>
    );
  }

  if (!openSignup) {
    return (
      <AuthLayout>
        <h1>Create an account</h1>
        <AuthSwitch />
        <p className="muted">
          This server creates accounts by invitation only. Ask your team for a join code.
        </p>
        <Link to="/signup" className="btn btn-primary btn-block">
          I have a join code
        </Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <h1>Start your workspace</h1>
      <p className="muted">
        Create an account for your organisation. You will own the new workspace and can invite
        your team with join codes.
      </p>
      <AuthSwitch />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <form onSubmit={submit} noValidate>
        <Field id="register-workspace" label="Organisation or team name" error={fieldErrors.workspace_name}>
          <input
            id="register-workspace"
            className="input"
            autoComplete="organization"
            required
            maxLength={120}
            value={form.workspace_name}
            onChange={(event) => update("workspace_name")(event.target.value)}
          />
        </Field>
        <Field id="register-name" label="Full name" error={fieldErrors.full_name}>
          <input
            id="register-name"
            className="input"
            autoComplete="name"
            required
            value={form.full_name}
            onChange={(event) => update("full_name")(event.target.value)}
          />
        </Field>
        <Field id="register-email" label="Work email" error={fieldErrors.email}>
          <input
            id="register-email"
            className="input"
            type="email"
            autoComplete="email"
            required
            value={form.email}
            onChange={(event) => update("email")(event.target.value)}
          />
        </Field>
        <Field
          id="register-password"
          label="Password"
          hint="At least 12 characters."
          error={fieldErrors.password}
        >
          <input
            id="register-password"
            className="input"
            type="password"
            autoComplete="new-password"
            required
            value={form.password}
            onChange={(event) => update("password")(event.target.value)}
          />
        </Field>
        <Button type="submit" variant="primary" className="btn-block" loading={busy}>
          Create account and workspace
        </Button>
      </form>
      <p className="muted auth-footnote">
        Joining an existing team? <Link to="/signup">Use their join code</Link> instead.
      </p>
    </AuthLayout>
  );
}
