"use client";

import { useState } from "react";
import { fetchReservas, listarCargosIncidencias, type Reserva, type CargoIncidencia, type ComprobantePago } from "@/lib/api";
import { formatMoney } from "@/lib/money";
import { formatDate } from "@/lib/format";

export function DestinosPago({ comprobante }: { comprobante: ComprobantePago }) {
  const ids = comprobante.cargos_incidencia_ids || [];
  const reservasIds = comprobante.reserva_ids || [];
  const [cargos, setCargos] = useState<CargoIncidencia[] | null>(null);
  const [reservas, setReservas] = useState<Reserva[] | null>(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);
  const simulado = comprobante.origen === "PASARELA_SIMULADA";

  async function consultar(abierto: boolean) {
    if (!abierto || cargos || reservas || cargando) return;
    setCargando(true);
    setError("");
    try {
      if (reservasIds.length) {
        const lista = await fetchReservas();
        setReservas(lista.filter((r) => reservasIds.includes(r.id)));
      } else {
        const lista = await listarCargosIncidencias(comprobante.departamento_id);
        setCargos(lista.filter((c) => ids.includes(c.id)));
      }
    } catch {
      setError("No pudimos consultar los conceptos. Cierra y vuelve a abrir para reintentar.");
    } finally { setCargando(false); }
  }

  return (
    <div className="mt-1 space-y-1 text-xs font-normal">
      {simulado && <span className="inline-block rounded bg-brand-50 px-2 py-1 font-semibold text-brand-700">Pago en línea</span>}
      {ids.length === 0 && reservasIds.length === 0 ? <p className="text-muted">Pago de cuotas</p> :
    <details onToggle={(e) => void consultar(e.currentTarget.open)}>
      <summary className="cursor-pointer text-brand-700">Pago dirigido · {reservasIds.length ? `${reservasIds.length} reserva(s)` : `${ids.length} concepto(s) de incidencias`}</summary>
      {cargando && <p role="status">Cargando conceptos…</p>}
      {error && <p role="alert">{error}</p>}
      <ul className="mt-1 space-y-1">
        {cargos?.map((c) => <li key={c.id}>{c.concepto} · {formatMoney(c.monto, c.moneda)}</li>)}
        {reservas?.map((r) => <li key={r.id}>{r.area_nombre || "Área común"} · {formatDate(r.fecha_reserva)} · {r.hora_inicio.slice(0, 5)} · {formatMoney(r.costo_reserva, r.moneda)}</li>)}
      </ul>
    </details>}
    </div>
  );
}
