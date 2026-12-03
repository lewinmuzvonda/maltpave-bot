const TZ = "Africa/Harare";

export function formatPhone(phone: string) {
  const p = phone.replace(/\D/g, "");
  if (p.startsWith("263") && p.length === 12) return `+263 ${p.slice(3, 5)} ${p.slice(5, 8)} ${p.slice(8)}`;
  return `+${p}`;
}

export function initials(name: string | null | undefined, phone: string) {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (parts.length) return (parts[0][0] + (parts[1]?.[0] ?? "")).toUpperCase();
  return phone.slice(-2);
}

function parts(d: Date) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
}

export function shortTime(iso: string | null | undefined) {
  if (!iso) return "";
  const d = new Date(iso);
  const now = new Date();
  if (parts(d) === parts(now)) {
    return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }).format(d);
  }
  if (now.getTime() - d.getTime() < 6 * 86_400_000) {
    return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short" }).format(d);
  }
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, day: "numeric", month: "short" }).format(d);
}

export function clockTime(iso: string) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

export function dayLabel(iso: string) {
  const d = new Date(iso);
  const today = parts(new Date());
  const yesterday = parts(new Date(Date.now() - 86_400_000));
  if (parts(d) === today) return "Today";
  if (parts(d) === yesterday) return "Yesterday";
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "long", day: "numeric", month: "long" }).format(d);
}

export function dayKey(iso: string) {
  return parts(new Date(iso));
}

export function dateTime(iso: string | null | undefined) {
  if (!iso) return "Never";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ, day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(new Date(iso));
}

export function chartDay(day: string, withWeekday = false) {
  const d = new Date(`${day}T12:00:00Z`);
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short", ...(withWeekday ? { weekday: "short" } : {}),
  }).format(d);
}

export const EVENT_LABELS: Record<string, string> = {
  quote: "Quote request",
  site_visit: "Site visit",
  agent_request: "Asked for a person",
};

export function senderLabel(sentBy: string | null, me?: string) {
  if (!sentBy || sentBy === "bot") return "Bot";
  if (sentBy.startsWith("staff:")) return `Staff ${formatPhone(sentBy.slice(6))}`;
  if (sentBy.startsWith("admin:")) {
    const email = sentBy.slice(6);
    return email === me ? "You" : email;
  }
  return sentBy;
}

const SERVICE_IMAGES: [RegExp, string][] = [
  [/tar|road/i, "/brand/svc-tar.jpg"],
  [/drive|pav/i, "/brand/svc-drive.jpg"],
  [/pothole/i, "/brand/svc-pothole.jpg"],
  [/epoxy|floor/i, "/brand/svc-epoxy.jpg"],
  [/court|tennis|basket/i, "/brand/svc-courts.jpg"],
  [/pool/i, "/brand/svc-pools.jpg"],
  [/grass|turf/i, "/brand/svc-grass.jpg"],
];

export function serviceImage(service: string | null | undefined) {
  if (!service) return null;
  return SERVICE_IMAGES.find(([re]) => re.test(service))?.[1] ?? null;
}

export function harareNow() {
  const now = new Date();
  const time = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }).format(now);
  const [weekday, hour] = [
    new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short" }).format(now),
    Number(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "numeric", hourCycle: "h23" }).format(now)),
  ];
  const minute = Number(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, minute: "numeric" }).format(now));
  const t = hour + minute / 60;
  const open = ["Mon", "Tue", "Wed", "Thu", "Fri"].includes(weekday) ? t >= 8 && t < 17 : weekday === "Sat" ? t >= 8 && t < 13 : false;
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  return { time, open, greeting };
}

export function firstName(email: string) {
  const local = email.split("@")[0];
  if (!/[._-]/.test(local)) return "";
  const first = local.split(/[._-]+/)[0].replace(/\d+/g, "");
  if (first.length < 2) return "";
  return first[0].toUpperCase() + first.slice(1).toLowerCase();
}

export function leadDate(local: string) {
  const m = local.match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2})/);
  if (!m) return local;
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(m[2]) - 1];
  return `${Number(m[3])} ${month}, ${m[4]}`;
}
