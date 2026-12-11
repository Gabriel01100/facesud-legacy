import { useCallback, useState } from "react";
import { adminRequest, seriesKeys } from "./api";
import type { Overview } from "./api";
import { auditLabel, dateText, Load, useAdminQuery } from "./AdminControls";

const metricLabels: Record<string, string> = {
  accounts: "Cuentas registradas", active_accounts: "Cuentas habilitadas", new_accounts: "Nuevos registros",
  verification_pending: "Vinculaciones abiertas", posts: "Publicaciones del período", groups: "Sectores activos",
  reports_pending: "Reportes abiertos visibles",
};

const chartLabels = {
  registrations: "Registros", activity: "Última actividad registrada", posts: "Publicaciones",
  reports_opened: "Reportes recibidos", reports_resolved: "Reportes cerrados",
};
const activityLabels: Record<string, string> = {
  registration: "Nuevo registro", verification: "Solicitud de vinculación",
  report_opened: "Reporte recibido", report_resolved: "Caso cerrado",
};

function Chart({ series, kind }: { series: Overview["series"]; kind: (typeof seriesKeys)[number] }) {
  const top = Math.max(1, ...series.map((point) => point[kind]));
  const points = series.map((point, i) => {
    const x = series.length === 1 ? 135 : 8 + i / (series.length - 1) * 254;
    return `${x},${77 - point[kind] / top * 66}`;
  }).join(" ");
  const total = series.reduce((sum, point) => sum + point[kind], 0);
  return <figure className="admin-chart">
    <figcaption>{chartLabels[kind]} <strong>{total.toLocaleString("es-AR")}</strong></figcaption>
    <svg viewBox="0 0 270 86" role="img" aria-label={`${chartLabels[kind]}. Total ${total}. Máximo diario ${top === 1 && !total ? 0 : top}.`}>
      <line x1="8" y1="77" x2="262" y2="77" className="admin-chart-axis" />
      {series.length === 1 ? <circle cx="135" cy={77 - (series[0]?.[kind] ?? 0) / top * 66} r="4" fill="currentColor" />
        : <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />}
    </svg>
    <div className="admin-chart-period"><span>{series[0]?.day}</span><span>{series.at(-1)?.day}</span></div>
  </figure>;
}

export default function AdminOverview() {
  const [period, setPeriod] = useState("30");
  const [custom, setCustom] = useState({ start: "", end: "" });
  const key = period === "custom" ? (custom.start && custom.end ? new URLSearchParams(custom).toString() : "days=30")
    : `days=${period}`;
  const load = useCallback((signal: AbortSignal) => adminRequest<Overview>(`overview?${key}`, { signal }), [key]);
  const result = useAdminQuery(key, load);
  return <>
    <div className="admin-filters"><label>Período <select value={period} onChange={(event) => setPeriod(event.target.value)}>
      <option value="7">Últimos 7 días</option><option value="30">Últimos 30 días</option><option value="90">Últimos 90 días</option>
      <option value="custom">Personalizado</option>
    </select></label>
    {period === "custom" && <form className="admin-filters" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      setCustom({ start: String(form.get("start")), end: String(form.get("end")) });
    }}>
      <label>Desde <input name="start" type="date" required defaultValue={custom.start} /></label>
      <label>Hasta <input name="end" type="date" required defaultValue={custom.end} /></label>
      <button className="feed-action">Aplicar período</button>
    </form>}</div>
    <Load result={result}>{(data) => <>
      <dl className="admin-metrics">{Object.entries(data.metrics).map(([key, value]) => (
        <div key={key} className="admin-card"><dt>{metricLabels[key] ?? key}</dt><dd>{value.toLocaleString("es-AR")}</dd></div>
      ))}</dl>
      <section className="admin-card"><h2>Evolución del período</h2>
        <div className="admin-charts">{seriesKeys.map((kind) => <Chart key={kind} kind={kind} series={data.series} />)}</div>
        <p className="admin-muted">La actividad muestra la última marca de sesión por cuenta, en UTC.</p>
      </section>
      {data.recent.length > 0 && <section className="admin-card"><h2>Actividad reciente</h2>
        <ul className="admin-event-list">{data.recent.map((item, i) => <li key={`${item.at}/${i}`}>
          <strong>{activityLabels[item.kind] ?? auditLabel(item.kind)}</strong><time dateTime={item.at}>{dateText(item.at)}</time>
        </li>)}</ul>
      </section>}
    </>}</Load>
  </>;
}
