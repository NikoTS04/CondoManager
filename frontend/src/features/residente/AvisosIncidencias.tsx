"use client";

import { useCallback, useEffect, useState } from "react";
import { listarAlertasIncidencia, type AlertaIncidencia } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";

export function useAvisosIncidencias(departamentoId: string) {
  const [revision, setRevision] = useState(0);
  const [limite, setLimite] = useState(50);
  const [resultado, setResultado] = useState<{ unidad: string; items: AlertaIncidencia[]; hayMas: boolean }>();
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(true);
  const actualizar = useCallback(() => { setLimite(50); setRevision((r) => r + 1); }, []);
  useEffect(() => {
    const control = new AbortController();
    setCargando(true);
    setError("");
    async function cargar() {
      const items: AlertaIncidencia[] = [];
      let hayMas = false;
      for (let offset = 0; offset < limite; offset += 50) {
        const pagina = await listarAlertasIncidencia(departamentoId, offset, control.signal);
        items.push(...pagina.items);
        hayMas = pagina.hay_mas;
        if (!hayMas) break;
      }
      if (!control.signal.aborted) setResultado({ unidad: departamentoId, items, hayMas });
    }
    if (departamentoId) cargar()
      .catch(() => { if (!control.signal.aborted) setError("No pudimos consultar los reportes abiertos. Puedes reintentar; al enviar se verifican posibles duplicados."); })
      .finally(() => { if (!control.signal.aborted) setCargando(false); });
    else { setResultado(undefined); setCargando(false); }
    return () => control.abort();
  }, [departamentoId, revision, limite]);
  return {
    items: resultado?.unidad === departamentoId ? resultado.items : [],
    hayMas: resultado?.unidad === departamentoId && resultado.hayMas,
    cargando, error, actualizar, cargarMas: () => setLimite((n) => n + 50),
  };
}

export function ListaAvisos({ items }: { items: AlertaIncidencia[] }) {
  return <ul className="max-h-64 space-y-2 overflow-y-auto text-sm" aria-label="Reportes abiertos compartidos">
    {items.map((i) => <li key={i.id} className="break-words">
      <strong>{i.categoria_confirmada ?? i.categoria}</strong> · {i.ubicacion}
      {i.alcance === "CONDOMINIO" && <span className="block font-medium">Reportado para todo el condominio</span>}
      <span className="block text-xs text-muted">{i.estado.replaceAll("_", " ")} · {formatDateTime(i.creado_en)}</span>
    </li>)}
  </ul>;
}

export function AvisosIncidencias({ consulta }: { consulta: ReturnType<typeof useAvisosIncidencias> }) {
  return <section className="max-w-4xl space-y-3" aria-label="Avisos de incidencias">
    {consulta.cargando ? <p role="status" className="text-sm text-muted">Consultando reportes abiertos…</p>
      : consulta.error ? <Alert tone="warning" action={<Button variant="secondary" onClick={consulta.actualizar}>Reintentar avisos</Button>}>{consulta.error}</Alert>
      : consulta.items.length > 0 ? <Alert tone="info" title="Ya hay reportes abiertos en tu torre o para todo el condominio">
        <p className="mb-3">Revisa estos avisos antes de reportar el mismo desperfecto.</p>
        <ListaAvisos items={consulta.items} />
      </Alert> : <p className="text-sm text-muted">No hay reportes abiertos compartidos en tu torre o condominio.</p>}
    <div className="flex flex-wrap gap-2">
      <Button variant="ghost" size="sm" disabled={consulta.cargando} onClick={consulta.actualizar}>Actualizar avisos</Button>
      {consulta.hayMas && <Button variant="secondary" size="sm" disabled={consulta.cargando} onClick={consulta.cargarMas}>Ver más reportes abiertos</Button>}
    </div>
  </section>;
}
