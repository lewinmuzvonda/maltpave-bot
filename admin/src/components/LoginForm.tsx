"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";

export function LoginForm() {
  const params = useSearchParams();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const codeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  useEffect(() => {
    if (step === "code") codeRef.current?.focus();
  }, [step]);

  async function requestCode(e?: React.FormEvent) {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/start", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Something went wrong.");
      setStep("code");
      setCode("");
      setCooldown(60);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/verify", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email, code }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Something went wrong.");
      const next = params.get("next");
      window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="login-card">
      <span className="eyebrow">WhatsApp desk</span>
      {step === "email" ? (
        <>
          <h1>Sign in</h1>
          <p>Use your work email. We&apos;ll send you a 6-digit code.</p>
          <form onSubmit={requestCode}>
            <label htmlFor="email">Work email</label>
            <input
              id="email" className="input" type="email" autoComplete="email" inputMode="email" required autoFocus
              value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@maltpave.co.zw"
            />
            {error && <div className="alert alert-error" role="alert">{error}</div>}
            <button className="btn btn-primary" type="submit" disabled={busy || !email}>
              {busy ? "Sending code…" : "Email me a code"}
            </button>
          </form>
        </>
      ) : (
        <>
          <h1>Check your inbox</h1>
          <p>
            If <b>{email}</b> has access, a code from noreply@crowela.com is on its way. It works for 10 minutes.
          </p>
          <form onSubmit={verify}>
            <label htmlFor="code">6-digit code</label>
            <input
              id="code" ref={codeRef} className="input code-input" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9 ]*" maxLength={7} required value={code}
              onChange={(e) => setCode(e.target.value.replace(/[^\d]/g, "").slice(0, 6))} placeholder="000000"
            />
            {error && <div className="alert alert-error" role="alert">{error}</div>}
            <button className="btn btn-primary" type="submit" disabled={busy || code.length !== 6}>
              {busy ? "Signing in…" : "Sign in"}
            </button>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setStep("email"); setError(""); }}>
                Use another email
              </button>
              <button type="button" className="btn btn-ghost btn-sm" disabled={cooldown > 0 || busy} onClick={() => requestCode()}>
                {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
              </button>
            </div>
          </form>
        </>
      )}
      <p className="login-foot">Access is limited to Maltpave staff. Ask an admin to add your email.</p>
    </div>
  );
}
