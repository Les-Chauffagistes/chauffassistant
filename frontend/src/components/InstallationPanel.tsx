import { useEffect, useState } from "react";
import type { Installation, Equipment } from "../models/installation";
import { createID } from "../lib/id";
import { clone } from "../lib/api";
export function InstallationPanel({
  layout,
  miners,
  sensors,
  busy,
  onSave,
}: {
  layout: Installation;
  miners: Equipment[];
  sensors: Equipment[];
  busy: boolean;
  onSave: (layout: Installation) => void;
}) {
  const [draft, setDraft] = useState(() => clone(layout)),
    [houseName, setHouseName] = useState(""),
    [roomName, setRoomName] = useState(""),
    [houseID, setHouseID] = useState("");
  useEffect(() => setDraft(clone(layout)), [layout]);
  function update(fn: (draft: Installation) => void) {
    setDraft((old) => {
      const next = clone(old);
      fn(next);
      return next;
    });
  }
  function removeRooms(d: Installation, ids: string[]) {
    d.rooms = d.rooms.filter((r) => !ids.includes(r.id));
    d.assignments = d.assignments.filter((a) => !ids.includes(a.room_id));
  }
  return (
    <>
      <section className="settings-section">
        <div className="section-head">
          <h2>Maisons et pièces</h2>
          <button
            className="primary"
            disabled={busy}
            onClick={() => onSave(draft)}
          >
            Enregistrer l’organisation
          </button>
        </div>
        <div className="grid two">
          <form
            className="device"
            onSubmit={(e) => {
              e.preventDefault();
              if (!houseName.trim()) return;
              const id = createID();
              update((d) => d.houses.push({ id, name: houseName.trim() }));
              setHouseID(id);
              setHouseName("");
            }}
          >
            <h3>Ajouter une maison</h3>
            <label>
              Nom
              <input
                value={houseName}
                onChange={(e) => setHouseName(e.target.value)}
                placeholder="Maison principale"
                required
                maxLength={80}
              />
            </label>
            <button className="outline" disabled={busy}>
              Ajouter la maison
            </button>
          </form>
          <form
            className="device"
            onSubmit={(e) => {
              e.preventDefault();
              if (!roomName.trim() || !houseID) return;
              update((d) =>
                d.rooms.push({
                  id: createID(),
                  house_id: houseID,
                  name: roomName.trim(),
                }),
              );
              setRoomName("");
            }}
          >
            <h3>Ajouter une pièce</h3>
            <label>
              Maison
              <select
                value={houseID}
                onChange={(e) => setHouseID(e.target.value)}
                required
              >
                <option value="" disabled>
                  Choisir une maison
                </option>
                {draft.houses.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Nom
              <input
                value={roomName}
                onChange={(e) => setRoomName(e.target.value)}
                placeholder="Salon"
                required
                maxLength={80}
              />
            </label>
            <button className="outline" disabled={busy || !draft.houses.length}>
              Ajouter la pièce
            </button>
          </form>
        </div>
        {draft.houses.map((h) => (
          <article className="device house-editor" key={h.id}>
            <div className="section-head">
              <label>
                Maison
                <input
                  value={h.name}
                  maxLength={80}
                  onChange={(e) =>
                    update((d) => {
                      d.houses.find((x) => x.id === h.id)!.name =
                        e.target.value;
                    })
                  }
                />
              </label>
              <button
                className="outline danger"
                onClick={() =>
                  update((d) => {
                    removeRooms(
                      d,
                      d.rooms
                        .filter((r) => r.house_id === h.id)
                        .map((r) => r.id),
                    );
                    d.houses = d.houses.filter((x) => x.id !== h.id);
                  })
                }
              >
                Retirer la maison
              </button>
            </div>
            {draft.rooms
              .filter((r) => r.house_id === h.id)
              .map((r) => (
                <div className="section-head" key={r.id}>
                  <label>
                    Pièce
                    <input
                      value={r.name}
                      onChange={(e) =>
                        update((d) => {
                          d.rooms.find((x) => x.id === r.id)!.name =
                            e.target.value;
                        })
                      }
                    />
                  </label>
                  <button
                    className="outline danger"
                    onClick={() => update((d) => removeRooms(d, [r.id]))}
                  >
                    Retirer la pièce
                  </button>
                </div>
              ))}
          </article>
        ))}
        <h3>Affectations</h3>
        <div className="grid two">
          {[
            { kind: "miner", label: "Mineurs", items: miners },
            { kind: "sensor", label: "Capteurs", items: sensors },
          ].map((group) => (
            <article className="device" key={group.kind}>
              <h3>{group.label}</h3>
              {group.items.map((item) => (
                <label key={item.id}>
                  {item.name}
                  <select
                    value={
                      draft.assignments.find(
                        (a) => a.kind === group.kind && a.id === item.id,
                      )?.room_id || ""
                    }
                    onChange={(e) =>
                      update((d) => {
                        d.assignments = d.assignments.filter(
                          (a) => a.id !== item.id || a.kind !== group.kind,
                        );
                        if (e.target.value)
                          d.assignments.push({
                            id: item.id,
                            kind: group.kind,
                            room_id: e.target.value,
                          });
                      })
                    }
                  >
                    <option value="">Non affecté</option>
                    {draft.houses.map((h) => (
                      <optgroup key={h.id} label={h.name}>
                        {draft.rooms
                          .filter((r) => r.house_id === h.id)
                          .map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.name}
                            </option>
                          ))}
                      </optgroup>
                    ))}
                  </select>
                </label>
              ))}
            </article>
          ))}
        </div>
        <p className="muted">
          Ajouts et modifications à confirmer avec « Enregistrer l’organisation
          ».
        </p>
      </section>
    </>
  );
}
