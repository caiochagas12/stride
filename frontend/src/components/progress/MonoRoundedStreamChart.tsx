

import { useId } from "react";
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip } from "recharts";
import type { ProgressPoint } from "../../lib/training/progress";

interface Props { title: string; unit: string; data: ProgressPoint[]; emptyHint: string }
const number = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 2 });
const date = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString("en-US");
export function MonoRoundedStreamChart({ title, unit, data, emptyHint }: Props) {
  const gradient = `stream-${useId().replace(/:/g, "")}`;
  const plotted = data.map(point => ({ ...point, time: Date.parse(`${point.date}T12:00:00Z`) }));
  const last = data.at(-1);
  return <article className="progress-stream" aria-label={title}>
    <header><h2>{title}</h2><strong>{last ? number(last.value) : "—"} <small>{unit}</small></strong>{last && <span>Latest · {date(last.date)}</span>}</header>
    {data.length ? <>
      <div className="progress-stream-stage" role="img" aria-label={`${title}, ${data.length} records. Full values in the table below.`}>
        <ResponsiveContainer width="100%" height={200}>
          <AreaChart data={plotted} margin={{ top: 16, right: 12, left: 0, bottom: 5 }} accessibilityLayer>
            <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--accent)" stopOpacity={0.3}/><stop offset="100%" stopColor="var(--accent)" stopOpacity={0.02}/></linearGradient></defs>
            <XAxis dataKey="time" type="number" scale="time" domain={["dataMin", "dataMax"]} padding={{ left: 8, right: 18 }} tickFormatter={time => new Date(time).toLocaleDateString("en-US", { day: "numeric", month: "short", timeZone: "UTC" })} tickLine={false} axisLine={false} minTickGap={28} tick={{ fontSize: 11, fill: "var(--muted)" }}/>
            <YAxis domain={["auto", "auto"]} tickLine={false} axisLine={false} width={48} tick={{ fontSize: 11, fill: "var(--muted)" }}/>
            <Tooltip labelFormatter={time => new Date(Number(time)).toLocaleDateString("en-US", { timeZone: "UTC" })} formatter={value => [`${number(Number(value))} ${unit}`, title]} contentStyle={{ background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 12, color: "var(--ink)" }}/>
            <Area type="monotone" dataKey="value" name={title} stroke="var(--accent)" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" fill={`url(#${gradient})`} dot={{ r: 4, fill: "var(--accent)", strokeWidth: 0 }} activeDot={{ r: 6 }} isAnimationActive={false}/>
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <details className="progress-data"><summary>{data.length} {data.length === 1 ? "record" : "records"}</summary><div><table><caption>{title} · {unit}</caption><thead><tr><th>Date</th><th>Value</th>{data.some(p => p.detail) && <th>Completed sets</th>}</tr></thead><tbody>{data.map(p => <tr key={p.id}><td>{date(p.date)}</td><td>{number(p.value)} {unit}</td>{p.detail && <td>{p.detail}</td>}</tr>)}</tbody></table></div></details>
    </> : <p className="progress-empty">{emptyHint}</p>}
  </article>;
}
