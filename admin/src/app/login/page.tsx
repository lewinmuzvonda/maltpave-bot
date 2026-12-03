import { Suspense } from "react";
import type { Metadata } from "next";
import { LoginForm } from "@/components/LoginForm";

export const metadata: Metadata = { title: "Sign in" };

const SERVICES = ["Tar roads", "Driveways & paving", "Epoxy floors", "Sports courts", "Swimming pools", "Artificial grass"];

export default function LoginPage() {
  return (
    <main className="login">
      <section className="login-art" aria-label="Maltpave">
        <img className="logo" src="/brand/logo.png" alt="Maltpave, we perfect every surface" width={170} height={119} />
        <div>
          <h2>Every enquiry, <em>on one desk.</em></h2>
          <p>Quotes, site visits and customer chats from Maltpave&apos;s WhatsApp line, +263 79 088 6944, in one place.</p>
          <div className="svc-tags">{SERVICES.map((s) => <span key={s}>{s}</span>)}</div>
        </div>
      </section>
      <section className="login-side">
        <Suspense>
          <LoginForm />
        </Suspense>
      </section>
    </main>
  );
}
