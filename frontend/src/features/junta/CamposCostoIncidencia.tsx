"use client";

import { useState } from "react";
import { Field, Input } from "@/components/ui/Field";
import { addMoney, compareMoney, formatMoney, isValidMoney } from "@/lib/money";

export function CamposCostoIncidencia() {
  const [repuesto, setRepuesto] = useState("0.00");
  const [manoObra, setManoObra] = useState("0.00");
  const valido = [repuesto, manoObra].every((m) => isValidMoney(m) && compareMoney(m, "0.00") >= 0);
  return (
    <div className="space-y-4">
      <Field label="Repuesto / material" required={isValidMoney(repuesto) && compareMoney(repuesto, "0.00") > 0}
        hint="Puedes dejarlo vacío si no se necesitan repuestos.">
        <Input name="repuesto" maxLength={120}
          required={isValidMoney(repuesto) && compareMoney(repuesto, "0.00") > 0} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Monto del repuesto" required hint="Usa 0.00 si no aplica.">
          <Input name="monto_repuesto" required inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?"
            maxLength={13} value={repuesto} onChange={(e) => setRepuesto(e.target.value)} />
        </Field>
        <Field label="Monto de mano de obra" required hint="Usa 0.00 si no aplica.">
          <Input name="monto_mano_obra" required inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?"
            maxLength={13} value={manoObra} onChange={(e) => setManoObra(e.target.value)} />
        </Field>
      </div>
      <p className="rounded-lg bg-surface p-3 font-semibold" aria-live="polite" aria-atomic="true">
        Total de la incidencia: {valido ? formatMoney(addMoney(repuesto, manoObra)) : "—"}
      </p>
      <Field label="Evidencia del costo (opcional)" hint="Un solo archivo JPEG o PNG, hasta 3 MiB.">
        <Input name="evidencia" type="file" accept="image/jpeg,image/png" />
      </Field>
    </div>
  );
}
