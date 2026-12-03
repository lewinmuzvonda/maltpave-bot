"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { EVENT_LABELS, formatPhone, initials, leadDate, serviceImage } from "@/lib/format";
import { DownloadIcon, LeadsIcon, SearchIcon } from "./icons";

const EVENT_PILL: Record<string, string> = { quote: "pill-gold", site_visit: "pill-info", agent_request: "" };

type Lead = {
  id: number; ref: string | null; created_at: string; event: string; phone: string; name: string | null;
  service: string | null; property_type: string | null; size: string | null; location: string | null;
  photos: string | null; timing: string | null; visit_day: string | null; visit_slot: string | null;
};

function Location({ value }: { value: string | null }) {
  if (!value) return <span className="faint">–</span>;
  const m = value.match(/^(.*?)\s*(https:\/\/maps\.google\.com\/\?q=\S+)$/);
  if (m) return <a href={m[2]} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>{m[1] || "Map pin"}</a>;
  return <>{value}</>;
}

export function Leads() {
  const router = useRouter();
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [type, setType] = useState("all");

  useEffect(() => {
    api<{ leads: Lead[] }>("leads").then((d) => setLeads(d.leads)).catch((e) => setError(e.message));
  }, []);

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (leads ?? []).filter((l) =>
      (type === "all" || l.event === type) &&
      (!needle || [l.ref, l.name, l.phone, l.service, l.location].join(" ").toLowerCase().includes(needle)));
  }, [leads, q, type]);

  const photos = (l: Lead) => (l.photos ? l.photos.split(" ").filter(Boolean) : []);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">Pipeline</span>
          <h1>Leads</h1>
        </div>
        <div className="actions">
          {leads && <span className="faint" style={{ fontSize: 13 }}>{leads.length} total</span>}
          <a className="btn btn-navy" href="/api/bot/leads.csv" download><DownloadIcon />Export CSV</a>
        </div>
      </div>

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 14, alignItems: "center" }}>
        <div className="search" style={{ flex: "1 1 260px", maxWidth: 380 }}>
          <SearchIcon />
          <input className="input" type="search" placeholder="Search name, number, ref, service or site" value={q}
            onChange={(e) => setQ(e.target.value)} aria-label="Search leads" />
        </div>
        <div className="chips" role="group" aria-label="Lead type">
          {[["all", "All"], ["quote", "Quotes"], ["site_visit", "Site visits"], ["agent_request", "Asked for a person"]].map(([id, label]) => (
            <button key={id} className="chip" aria-pressed={type === id} onClick={() => setType(id)}>{label}</button>
          ))}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card leads-table">
        {leads && visible.length === 0 ? (
          <div className="empty"><div className="icon"><LeadsIcon /></div><h3>No leads</h3>{leads.length ? "Nothing matches that search." : "Quote requests and site visits from WhatsApp will appear here."}</div>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Ref</th><th>Service</th><th>Customer</th><th>Type</th><th>Logged</th><th>Property</th>
                  <th>Size</th><th>Site</th><th>Timing</th><th>Visit</th><th className="num">Photos</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((l) => (
                  <tr key={l.id} className="clickable" onClick={() => router.push(`/inbox?c=${l.phone}`)}>
                    <td className="nowrap">{l.ref ? <span className="ref">{l.ref}</span> : "–"}</td>
                    <td>
                      <div className="cell-svc">
                        {serviceImage(l.service) ? <img className="thumb" src={serviceImage(l.service)!} alt="" /> : <span className="thumb" />}
                        <span>{l.service ?? "Not chosen"}</span>
                      </div>
                    </td>
                    <td className="nowrap cell-cust"><b>{l.name ?? "–"}</b><span className="faint">{formatPhone(l.phone)}</span></td>
                    <td className="nowrap"><span className={`pill ${EVENT_PILL[l.event] ?? ""}`}>{EVENT_LABELS[l.event] ?? l.event}</span></td>
                    <td className="nowrap faint">{leadDate(l.created_at)}</td>
                    <td>{l.property_type ?? "–"}</td>
                    <td className="nowrap">{l.size ?? "–"}</td>
                    <td><Location value={l.location} /></td>
                    <td className="nowrap">{l.timing ?? "–"}</td>
                    <td className="nowrap">{l.visit_day ? `${l.visit_day}${l.visit_slot ? `, ${l.visit_slot}` : ""}` : "–"}</td>
                    <td className="num">
                      {photos(l).length
                        ? photos(l).map((p, i) => (
                          <a key={p} href={`/api/bot/media?url=${encodeURIComponent(p)}`} target="_blank" rel="noreferrer"
                            onClick={(e) => e.stopPropagation()} style={{ marginLeft: 6 }}>{i + 1}</a>))
                        : <span className="faint">0</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="lead-cards">
        {leads && visible.length === 0 && <div className="card empty"><h3>No leads</h3>Nothing to show yet.</div>}
        {visible.map((l) => (
          <Link key={l.id} href={`/inbox?c=${l.phone}`} className="card lead-card">
            {serviceImage(l.service)
              ? <img className="thumb thumb-lg" src={serviceImage(l.service)!} alt="" />
              : <div className="avatar" aria-hidden>{initials(l.name, l.phone)}</div>}
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <b>{l.name ?? formatPhone(l.phone)}</b>
              {l.ref && <span className="ref">{l.ref}</span>}
            </div>
            <div><span className={`pill ${EVENT_PILL[l.event] ?? ""}`}>{EVENT_LABELS[l.event] ?? l.event}</span> <span className="faint">{leadDate(l.created_at)}</span></div>
            {(l.service || l.property_type || l.size) && (
              <div className="muted">{[l.service, l.property_type, l.size].filter(Boolean).join(" · ")}</div>
            )}
            {l.location && <div className="muted">{l.location.replace(/\s*https:\/\/maps\.google\.com\/\?q=\S+$/, "") || "Map pin"}</div>}
            {(l.timing || l.visit_day) && (
              <div className="muted">{[l.timing, l.visit_day && `Visit ${l.visit_day}${l.visit_slot ? `, ${l.visit_slot}` : ""}`].filter(Boolean).join(" · ")}</div>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
