export async function sendLoginCode(email: string, code: string, minutes: number) {
  const key = process.env.RESEND_API_KEY;
  if (!key) {
    console.log(`[login code] ${email}: ${code}`);
    return;
  }
  const spaced = `${code.slice(0, 3)} ${code.slice(3)}`;
  const html = `<!doctype html><html><body style="margin:0;padding:32px 16px;background:#f4f4f2;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1b1b1a">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="100%" style="max-width:440px;background:#ffffff;border-radius:12px;padding:32px" cellpadding="0" cellspacing="0"><tr><td>
<p style="margin:0 0 4px;font-size:13px;color:#6b6a66;letter-spacing:.04em;text-transform:uppercase">Maltpave WhatsApp bot</p>
<h1 style="margin:0 0 20px;font-size:20px;font-weight:600">Your sign-in code</h1>
<p style="margin:0 0 24px;font-size:32px;font-weight:700;letter-spacing:.18em;font-family:ui-monospace,SFMono-Regular,Menlo,monospace">${spaced}</p>
<p style="margin:0 0 8px;font-size:14px;line-height:1.5;color:#3d3c39">Enter this code to sign in. It expires in ${minutes} minutes.</p>
<p style="margin:0;font-size:13px;line-height:1.5;color:#6b6a66">If you didn't try to sign in, you can ignore this email.</p>
</td></tr></table></td></tr></table></body></html>`;
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      from: process.env.EMAIL_FROM ?? "Maltpave Admin <noreply@crowela.com>",
      to: [email],
      subject: `${spaced} is your Maltpave sign-in code`,
      html,
      text: `Your Maltpave sign-in code is ${spaced}. It expires in ${minutes} minutes.`,
    }),
  });
  if (!res.ok) throw new Error(`Resend ${res.status}: ${(await res.text()).slice(0, 300)}`);
}
