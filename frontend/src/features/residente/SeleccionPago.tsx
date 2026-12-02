"use client";

import { formatMoney, type Moneda } from "@/lib/money";

export interface ObligacionPago {
  id: string;
  concepto: string;
  detalle: string;
  importe: string;
  bloqueado?: boolean;
  estadoPago?: string;
}

export function SeleccionPago({ items, seleccion, onChange, moneda, completo, onModoChange }: {
  items: ObligacionPago[]; seleccion: string[]; onChange: (ids: string[]) => void;
  moneda: Moneda; completo: boolean; onModoChange: (completo: boolean) => void;
}) {
  return <div className="space-y-3">
    <fieldset className="flex flex-wrap gap-x-4 gap-y-2">
      <legend className="mb-2 text-sm font-medium">Forma de pago</legend>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="radio" name="forma-pago" checked={completo} onChange={() => onModoChange(true)} />
        Pago completo
      </label>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="radio" name="forma-pago" checked={!completo} onChange={() => onModoChange(false)} />
        Pago en partes
      </label>
    </fieldset>
    <p className="text-xs text-muted">{completo ? "Todas las obligaciones de este grupo están seleccionadas." : "Marca las obligaciones completas que cubre tu comprobante."}</p>
    <ul className="max-h-72 overflow-y-auto divide-y divide-line rounded-lg border border-line" aria-label="Obligaciones a pagar">
      {items.map((item) => <li key={item.id}>
        <label className="flex cursor-pointer items-start gap-3 p-3 text-sm">
          <input type="checkbox" className="mt-1" checked={seleccion.includes(item.id)} disabled={item.bloqueado}
            onChange={(e) => onChange(e.target.checked ? [...seleccion, item.id] : seleccion.filter((id) => id !== item.id))} />
          <span className="min-w-0 flex-1 break-words"><span className="font-medium">{item.concepto}</span>
            <span className="mt-1 block text-xs text-muted">{item.detalle}</span>
            {item.estadoPago && <span className="mt-1 block text-xs font-semibold text-brand-700">{item.estadoPago}</span>}
          </span>
          <span className="shrink-0 font-semibold tabular-nums">{formatMoney(item.importe, moneda)}</span>
        </label>
      </li>)}
    </ul>
    {items.length === 0 && <p className="text-sm text-muted">No tienes obligaciones pendientes pagables en este grupo.</p>}
  </div>;
}
