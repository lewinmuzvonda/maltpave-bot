"use client";

import { useEffect, useRef, useState } from "react";
import { chartDay } from "@/lib/format";

export type DayPoint = { day: string; in: number; out: number; leads: number };

const H = 220;
const PAD = { top: 10, right: 8, bottom: 26, left: 34 };

function niceMax(v: number) {
  if (v <= 4) return 4;
  const pow = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * pow >= v) return m * pow;
  return 10 * pow;
}

function barPath(x: number, y: number, w: number, h: number) {
  if (h <= 0) return "";
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

export function DailyChart({ data }: { data: DayPoint[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const innerW = width - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const max = niceMax(Math.max(1, ...data.map((d) => Math.max(d.in, d.out))));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(max * f * 100) / 100);
  const band = innerW / data.length;
  const groupW = Math.min(band * 0.72, 44);
  const barW = Math.max(2, (groupW - 2) / 2);
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH;
  const labelEvery = Math.ceil(data.length / Math.max(2, Math.floor(innerW / 56)));

  const h = hover === null ? null : data[hover];
  const tipLeft = hover === null ? 0 : Math.min(Math.max(PAD.left + band * hover + band / 2 - 80, 0), width - 170);

  return (
    <div className="chart-wrap" ref={ref}>
      <svg className="chart-svg" width={width} height={H} role="img"
        aria-label={`Messages per day: ${data.reduce((n, d) => n + d.in, 0)} received, ${data.reduce((n, d) => n + d.out, 0)} sent`}
        onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line className={t === 0 ? "axis" : "grid"} x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} />
            <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end">{t}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const gx = PAD.left + band * i + (band - groupW) / 2;
          return (
            <g key={d.day}>
              <rect className={`hover-band${hover === i ? " on" : ""}`} x={PAD.left + band * i} y={PAD.top} width={band} height={innerH} />
              <path d={barPath(gx, y(d.in), barW, y(0) - y(d.in))} fill="var(--series-1)" />
              <path d={barPath(gx + barW + 2, y(d.out), barW, y(0) - y(d.out))} fill="var(--series-2)" />
              {(i % labelEvery === 0 || i === data.length - 1) && (data.length - 1 - i >= labelEvery || i === data.length - 1) && (
                <text x={PAD.left + band * i + band / 2} y={H - 8} textAnchor="middle">{chartDay(d.day)}</text>
              )}
              <rect x={PAD.left + band * i} y={0} width={band} height={H} fill="transparent" tabIndex={0}
                aria-label={`${chartDay(d.day, true)}: ${d.in} received, ${d.out} sent, ${d.leads} leads`}
                onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} />
            </g>
          );
        })}
      </svg>
      {h && (
        <div className="tooltip" style={{ left: tipLeft, top: 4 }} aria-hidden>
          <div className="t-head">{chartDay(h.day, true)}</div>
          <div className="t-row"><span><i className="swatch" style={{ background: "var(--series-1)" }} />Received</span><b>{h.in}</b></div>
          <div className="t-row"><span><i className="swatch" style={{ background: "var(--series-2)" }} />Sent</span><b>{h.out}</b></div>
          <div className="t-row"><span>Leads</span><b>{h.leads}</b></div>
        </div>
      )}
    </div>
  );
}
