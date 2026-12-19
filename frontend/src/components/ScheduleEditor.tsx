import type { TimeSlot } from "../models/heating";
export function ScheduleEditor({
  value,
  onChange,
  fallback,
}: {
  value: TimeSlot[];
  onChange: (value: TimeSlot[]) => void;
  fallback: number;
}) {
  const update = (index: number, patch: Partial<TimeSlot>) =>
    onChange(
      value.map((slot, i) => (i === index ? { ...slot, ...patch } : slot)),
    );
  return (
    <div className="schedule-editor">
      <h4>Programmation quotidienne</h4>
      {value.map((slot, index) => (
        <div className="schedule-row" key={index}>
          <label>
            Début
            <input
              type="time"
              value={slot.start}
              onChange={(e) => update(index, { start: e.target.value })}
              required
            />
          </label>
          <label>
            Fin
            <input
              type="time"
              value={slot.end}
              onChange={(e) => update(index, { end: e.target.value })}
              required
            />
          </label>
          <label>
            Consigne (°C)
            <input
              type="number"
              min={5}
              max={26}
              step={0.1}
              value={slot.target}
              onChange={(e) =>
                update(index, { target: Number(e.target.value) })
              }
            />
          </label>
          <button
            type="button"
            className="outline danger"
            onClick={() => onChange(value.filter((_, i) => i !== index))}
          >
            Retirer cette plage
          </button>
        </div>
      ))}
      <button
        type="button"
        className="outline"
        disabled={value.length >= 48}
        onClick={() =>
          onChange([
            ...value,
            { start: "22:00", end: "06:00", target: fallback },
          ])
        }
      >
        Ajouter une plage horaire
      </button>
      <p className="muted">
        Les plages peuvent traverser minuit. Hors plage : {fallback} °C.
      </p>
    </div>
  );
}
