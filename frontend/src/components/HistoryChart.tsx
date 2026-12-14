import { useId, useState, type PointerEvent } from "react";
export type ChartSample = { time: string; value: number | null };
const number = (v: number) =>
  new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 }).format(v);
export function HistoryChart({
  samples,
  metric,
  label,
  unit,
}: {
  samples: ChartSample[];
  metric: string;
  label: string;
  unit: string;
}) {
  const description = useId();
  const [selected, setSelected] = useState<number | null>(null);
  const valid = samples
    .filter((s) => s.value !== null && Number.isFinite(Date.parse(s.time)))
    .sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  if (!valid.length)
  return (
    <p className="muted">Aucune mesure disponible pour cette sélection.</p>
  );
  const min = Math.min(...valid.map((p) => p.value!));
  const max = Math.max(min + 1, ...valid.map((p) => p.value!));
  const start = Date.parse(valid[0].time),
    end = Date.parse(valid.at(-1)!.time);
  const span = Math.max(60000, end - start);
  const x = (time: string) => 88 + ((Date.parse(time) - start) / span) * 680;
  const y = (value: number) => 250 - ((value - min) / (max - min)) * 210;
  const activeIndex =
    selected === null ? null : Math.min(selected, valid.length - 1);
  const active = activeIndex === null ? null : valid[activeIndex];
  let path = "",
    connected = false,
    last = 0;
  for (const sample of [...samples].sort(
    (a, b) => Date.parse(a.time) - Date.parse(b.time),
  )) {
    if (sample.value === null || !Number.isFinite(Date.parse(sample.time))) {
      connected = false;
      continue;
    }
    const time = Date.parse(sample.time);
    path += `${connected && time - last < 180000 ? "L" : "M"}${x(sample.time)},${y(sample.value)} `;
    connected = true;
    last = time;
  }
  const date = (time: number, short = false) =>
    new Date(time).toLocaleString(
      "fr-FR",
      short
        ? {
            day: "2-digit",
            month: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
          }
        : {
            day: "2-digit",
            month: "long",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          },
    );
  const readout = active
    ? `${date(Date.parse(active.time))} — ${label} : ${number(active.value!)} ${unit}`
    : "Survolez ou touchez la courbe pour lire une mesure. Au clavier, utilisez le curseur ci-dessous.";
    function selectPoint(event: PointerEvent<SVGSVGElement>) {
      const bounds = event.currentTarget.getBoundingClientRect();
      const position = ((event.clientX - bounds.left) / bounds.width) * 820;
      let nearest = 0;
      valid.forEach((sample, index) => {
        if (
          Math.abs(x(sample.time) - position) <
          Math.abs(x(valid[nearest].time) - position)
        )
          nearest = index;
      });
      setSelected(nearest);
    }
  return (
    <div className="history-chart">
      <div className="chart-caption">
        <strong>{label}</strong>
        <span>
          {valid.length} point{valid.length > 1 ? "s" : ""} · {unit}
        </span>
      </div>
      <p className="muted">
        Échelle : {min.toFixed(1)} à {max.toFixed(1)} {unit}
      </p>
      <div className="chart-viewport">
        <svg
          viewBox="0 0 820 320"
          role="img"
          aria-label={"Évolution de " + metric}
          aria-describedby={description}
          onPointerMove={selectPoint}
          onPointerDown={selectPoint}
        >
          <title>
            {label} en {unit}, du {date(start)} au {date(end)}
          </title>
          {[0, 1, 2, 3, 4].map((index) => {
            const v = min + ((max - min) * index) / 4;
            return (
              <g key={index}>
                <line
                  x1="88"
                  x2="768"
                  y1={y(v)}
                  y2={y(v)}
                  className="chart-grid"
                />
                <text x="76" y={y(v) + 5} textAnchor="end">
                  {number(v)}
                </text>
              </g>
            );
          })}
          <path d="M88 40 V250 H768" className="chart-axis" fill="none" />
          <text x="88" y="20">
            {label} ({unit})
          </text>
          {[0, 1, 2, 3, 4].map((index) => (
            <g key={index}>
              <line
                x1={88 + index * 170}
                x2={88 + index * 170}
                y1="250"
                y2="257"
                className="chart-axis"
              />
              <text
                x={88 + index * 170}
                y="279"
                textAnchor={
                  index === 0 ? "start" : index === 4 ? "end" : "middle"
                }
              >
                {date(start + (span * index) / 4, true)}
              </text>
            </g>
          ))}
          <text x="768" y="309" textAnchor="end">
            Date et heure (heure locale)
          </text>
          <path d={path} fill="none" stroke="var(--accent)" strokeWidth="3" />
          {valid.length < 100 &&
            valid.map((sample, index) => (
              <circle
                key={index}
                cx={x(sample.time)}
                cy={y(sample.value!)}
                r="3.5"
                fill="var(--accent)"
              />
            ))}
          {active && (
            <g className="chart-active">
              <line
                x1={x(active.time)}
                x2={x(active.time)}
                y1="40"
                y2="250"
                stroke="var(--text-muted)"
                strokeDasharray="5 4"
              />
              <circle
                cx={x(active.time)}
                cy={y(active.value!)}
                r="6"
                fill="var(--accent)"
                stroke="var(--bg-main)"
                strokeWidth="2"
              />
              <rect
                x={Math.max(94, Math.min(520, x(active.time) - 100))}
                y="45"
                width="240"
                height="58"
                rx="6"
                fill="var(--bg-main)"
                stroke="var(--border-color)"
              />
              <text
                x={Math.max(106, Math.min(532, x(active.time) - 88))}
                y="68"
              >
                {number(active.value!)} {unit}
              </text>
              <text
                x={Math.max(106, Math.min(532, x(active.time) - 88))}
                y="89"
              >
                {date(Date.parse(active.time), true)}
              </text>
            </g>
          )}
        </svg>
      </div>
      <p
        id={description}
        className="chart-readout"
        role="status"
        aria-live="polite"
      >
        {readout}
      </p>
      <label className="chart-slider">
        Explorer les points de la courbe
        <input
          type="range"
          min="0"
          max={valid.length - 1}
          value={activeIndex ?? 0}
          aria-valuetext={
            active
              ? readout
              : `${date(start)} — ${number(valid[0].value!)} ${unit}`
          }
          onFocus={() => setSelected(activeIndex ?? 0)}
          onKeyDown={(event) => {
            if (event.key === "Home") setSelected(0);
            if (event.key === "End") setSelected(valid.length - 1);
          }}
          onChange={(e) => setSelected(Number(e.target.value))}
        />
      </label>
      <p className="muted">
        Les interruptions correspondent aux mesures indisponibles ou espacées de
        plus de trois minutes. Les relevés détaillés restent disponibles dans le
        tableau.
      </p>
    </div>
  );
}
