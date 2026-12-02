import { useCallback, useState } from "react";
import { ChevronDown, Megaphone, Plus } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState, SkeletonList } from "@/components/ui/Feedback";
import { cn } from "@/lib/cn";
import { confirmarComunicado, listarComunicados, type BorradorComunicado } from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  describirAudiencia,
  ESTADOS_ENVIO,
  minutosParaCaducar,
  ORDEN_ESTADOS,
  plural,
} from "@/features/junta/comunicadosEstados";
import { useRecurso } from "@/features/junta/useRecurso";

function EstadoLote({ lote }: { lote: BorradorComunicado }) {
  if (!lote.confirmado_en) {
    const minutos = minutosParaCaducar(lote.creado_en);
    return minutos > 0 ? (
      <Badge tone="warning">Borrador · caduca en {minutos} min</Badge>
    ) : (
      <Badge tone="neutral">Borrador caducado, no se envió</Badge>
    );
  }
  const conteos = ORDEN_ESTADOS.filter((estado) => (lote.conteos?.[estado] ?? 0) > 0);
  if (conteos.length === 0) return <Badge tone="info">En cola</Badge>;
  return (
    <>
      {conteos.map((estado) => (
        <Badge key={estado} tone={ESTADOS_ENVIO[estado].tone}>
          {lote.conteos?.[estado]} {ESTADOS_ENVIO[estado].plural}
        </Badge>
      ))}
    </>
  );
}

function LoteItem({
  lote,
  abierto,
  onAlternar,
  puedeConfirmar,
  confirmando,
  onConfirmar,
  onIrAEntrega,
}: {
  lote: BorradorComunicado;
  abierto: boolean;
  onAlternar: () => void;
  puedeConfirmar: boolean;
  confirmando: boolean;
  onConfirmar: () => void;
  onIrAEntrega: () => void;
}) {
  const borradorVigente = !lote.confirmado_en && minutosParaCaducar(lote.creado_en) > 0;
  const fallidos = lote.conteos?.FALLIDO_PERMANENTE ?? 0;
  const panelId = `lote-${lote.id}`;
  return (
    <li>
      <div className="flex items-start gap-3 px-4 py-3 sm:px-6">
        <button
          type="button"
          className="min-w-0 flex-1 text-left"
          aria-expanded={abierto}
          aria-controls={panelId}
          onClick={onAlternar}
        >
          <span className="flex items-start justify-between gap-3">
            <span className="min-w-0">
              <span className="block font-medium text-ink">{lote.contenido.titulo}</span>
              <span className="mt-0.5 block text-xs text-muted">
                {formatDate(lote.confirmado_en ?? lote.creado_en)} · {describirAudiencia(lote.contenido)} ·{" "}
                {plural(lote.cantidad, "persona", "personas")}
              </span>
            </span>
            <ChevronDown
              className={cn("mt-0.5 h-4 w-4 shrink-0 text-muted transition-transform", abierto && "rotate-180")}
              aria-hidden
            />
          </span>
          <span className="mt-2 flex flex-wrap gap-1.5">
            <EstadoLote lote={lote} />
          </span>
        </button>
        {puedeConfirmar && borradorVigente && (
          <Button size="sm" loading={confirmando} disabled={confirmando || lote.cantidad === 0} onClick={onConfirmar}>
            Confirmar envío
          </Button>
        )}
      </div>
      {abierto && (
        <div id={panelId} className="space-y-3 border-t border-line bg-canvas px-4 py-4 sm:px-6">
          <p className="whitespace-pre-wrap rounded-lg border border-line bg-surface p-3 text-sm text-ink">
            {lote.contenido.mensaje}
          </p>
          <p className="text-xs text-muted">Firmado por {lote.contenido.remitente || "Junta Directiva"}</p>
          {fallidos > 0 && (
            <Alert
              tone="warning"
              action={
                <Button variant="secondary" size="sm" onClick={onIrAEntrega}>
                  Revisar entregas
                </Button>
              }
            >
              {plural(fallidos, "correo no se entregó", "correos no se entregaron")}.
            </Alert>
          )}
          {lote.destinatarios.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer font-medium text-brand-700">
                Ver los {lote.destinatarios.length} destinatarios
              </summary>
              <ul className="mt-2 max-h-60 divide-y divide-line overflow-y-auto rounded-lg border border-line bg-surface">
                {lote.destinatarios.map((d) => (
                  <li key={d.usuario_id} className="flex flex-wrap justify-between gap-x-3 px-3 py-2">
                    <span>{d.nombre}</span>
                    <span className="text-muted">
                      Dpto. {d.departamento} · {d.email}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </li>
  );
}

export function ComunicadosLista({
  cid,
  isAuditor,
  version,
  onNuevo,
  onIrAEntrega,
}: {
  cid: string;
  isAuditor: boolean;
  /** Cambia para forzar recarga tras un envío. */
  version: number;
  onNuevo?: () => void;
  onIrAEntrega: () => void;
}) {
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` solo fuerza la recarga.
  const cargar = useCallback(() => listarComunicados(cid), [cid, version]);
  const { datos, cargando, error, recargar } = useRecurso(cargar);
  const [abierto, setAbierto] = useState<string | null>(null);
  const [confirmando, setConfirmando] = useState<string | null>(null);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);

  async function confirmar(id: string) {
    setConfirmando(id);
    setErrorAccion(null);
    try {
      await confirmarComunicado(id);
      recargar();
    } catch (e) {
      setErrorAccion(e instanceof Error ? e.message : "No se pudo confirmar el borrador.");
    } finally {
      setConfirmando(null);
    }
  }

  const lotes = [...(datos ?? [])].sort((a, b) => b.creado_en.localeCompare(a.creado_en));

  return (
    <Card>
      {errorAccion && (
        <div className="px-4 pt-4 sm:px-6">
          <Alert tone="danger" onDismiss={() => setErrorAccion(null)}>
            {errorAccion}
          </Alert>
        </div>
      )}
      {cargando && !datos ? (
        <div className="p-4 sm:p-6">
          <SkeletonList rows={3} label="Cargando comunicados" />
        </div>
      ) : error ? (
        <div className="p-4 sm:p-6">
          <Alert
            tone="danger"
            title="No pudimos cargar los comunicados"
            action={
              <Button variant="secondary" size="sm" onClick={recargar}>
                Reintentar
              </Button>
            }
          >
            {error}
          </Alert>
        </div>
      ) : lotes.length === 0 ? (
        <EmptyState
          icon={Megaphone}
          title="Aún no hay comunicados"
          description="Los comunicados enviados a los residentes aparecerán aquí con su estado de entrega."
          action={
            onNuevo && (
              <Button icon={<Plus className="h-4 w-4" />} onClick={onNuevo}>
                Nuevo comunicado
              </Button>
            )
          }
        />
      ) : (
        <ul className="divide-y divide-line" aria-label="Comunicados">
          {lotes.map((lote) => (
            <LoteItem
              key={lote.id}
              lote={lote}
              abierto={abierto === lote.id}
              onAlternar={() => setAbierto((actual) => (actual === lote.id ? null : lote.id))}
              puedeConfirmar={!isAuditor}
              confirmando={confirmando === lote.id}
              onConfirmar={() => void confirmar(lote.id)}
              onIrAEntrega={onIrAEntrega}
            />
          ))}
        </ul>
      )}
    </Card>
  );
}
