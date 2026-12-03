"use client";

import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { descargarBalanceMensual, listarBalancesPublicados, type BalancePublicado } from "@/lib/api";

export function BalancesPublicados({ cid, revision = 0 }: { cid: string; revision?: number }) {
  const [items, setItems] = useState<BalancePublicado[]>([]);
  const [offset, setOffset] = useState(0);
  const [hayMas, setHayMas] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const [descargando, setDescargando] = useState(false);
  const [recarga, setRecarga] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setCargando(true); setError(null);
    listarBalancesPublicados(cid, offset, abort.signal).then((datos) => {
      if (!abort.signal.aborted) { setItems(datos.items); setHayMas(datos.hay_mas); }
    }).catch((e: unknown) => { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar."); })
      .finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, offset, revision, recarga]);
  async function descargar(periodo: string) {
    setDescargando(true); setError(null);
    try { await descargarBalanceMensual(cid, periodo, true); }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo descargar."); }
    finally { setDescargando(false); }
  }
  return <Card aria-busy={cargando || descargando}>
    <CardHeader title="Balances publicados" description="Resumen financiero del condominio, sin deuda individual de terceros."
      actions={<Button variant="secondary" disabled={cargando} onClick={() => setRecarga((v) => v + 1)}>Actualizar</Button>} />
    <CardBody className="space-y-3">
      {error && <Alert tone="danger">{error}</Alert>}
      {cargando ? <p role="status">Cargando balances…</p> : items.length === 0 ? <p>No hay balances publicados.</p> :
        <ul className="space-y-2">{items.map((b) => <li key={b.periodo} className="flex flex-wrap items-center justify-between gap-2">
          <span>{b.periodo} · Publicado {new Date(b.publicado_en).toLocaleDateString("es-PE")}</span>
          <Button disabled={descargando} onClick={() => void descargar(b.periodo)}>Descargar resumen PDF</Button>
        </li>)}</ul>}
      <div className="flex gap-2">
        <Button variant="secondary" disabled={offset === 0 || cargando} onClick={() => setOffset(offset - 25)}>Anterior</Button>
        <Button variant="secondary" disabled={!hayMas || cargando} onClick={() => setOffset(offset + 25)}>Siguiente</Button>
      </div>
    </CardBody>
  </Card>;
}
