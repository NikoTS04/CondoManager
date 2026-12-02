import { useCallback, useState } from "react";
import { Building2, Plus } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/Feedback";
import { TabPanel, Tabs } from "@/components/ui/Tabs";
import { listarAlertasNotificacion, type BorradorComunicado, type NotificacionLog } from "@/lib/api";
import { ComunicadoEditor } from "@/features/junta/ComunicadoEditor";
import { ComunicadosLista } from "@/features/junta/ComunicadosLista";
import { plural } from "@/features/junta/comunicadosEstados";
import { EntregaCorreo } from "@/features/junta/EntregaCorreo";
import { useRecurso } from "@/features/junta/useRecurso";

export type VistaComunicados = "comunicados" | "entrega";

interface ComunicadosSectionProps {
  loading: boolean;
  notificaciones: NotificacionLog[];
  condominioId: string | null;
  isAuditor: boolean;
  onActualizada: () => void;
  /** Pestaña con la que se abre la sección (p. ej. desde Excepciones). */
  vistaInicial?: VistaComunicados;
}

const ID_TABS = "comunicados";

export function ComunicadosSection({
  loading,
  notificaciones,
  condominioId,
  isAuditor,
  onActualizada,
  vistaInicial = "comunicados",
}: ComunicadosSectionProps) {
  const [vista, setVista] = useState<VistaComunicados>(vistaInicial);
  const [editorAbierto, setEditorAbierto] = useState(false);
  const [version, setVersion] = useState(0);
  const [enviado, setEnviado] = useState<BorradorComunicado | null>(null);

  const cargarAlertas = useCallback(
    () => (condominioId ? listarAlertasNotificacion(condominioId) : Promise.resolve([])),
    [condominioId],
  );
  const alertas = useRecurso(condominioId ? cargarAlertas : null);
  const alertasAbiertas = alertas.datos?.length ?? 0;

  if (!condominioId) {
    return (
      <Card>
        <EmptyState
          icon={Building2}
          title="Elige un condominio"
          description="Selecciona el condominio en Configuración para ver y enviar sus comunicados."
        />
      </Card>
    );
  }

  function abrirEditor() {
    setEnviado(null);
    setEditorAbierto(true);
    setVista("comunicados");
  }

  function alEnviar(lote: BorradorComunicado) {
    setEditorAbierto(false);
    setEnviado(lote);
    setVersion((v) => v + 1);
    onActualizada();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-end sm:justify-between">
        <Tabs<VistaComunicados>
          idPrefix={ID_TABS}
          label="Vistas de comunicados"
          value={vista}
          onChange={setVista}
          className="min-w-0 flex-1 overflow-y-hidden"
          items={[
            { id: "comunicados", label: "Comunicados" },
            {
              id: "entrega",
              label: "Entrega y operación",
              badge:
                alertasAbiertas > 0 ? (
                  <span
                    className="rounded-full bg-danger-50 px-1.5 text-xs font-semibold text-danger-700"
                    aria-label={plural(alertasAbiertas, "alerta abierta", "alertas abiertas")}
                  >
                    {alertasAbiertas}
                  </span>
                ) : undefined,
            },
          ]}
        />
        {isAuditor ? (
          <Badge tone="audit" className="self-start sm:self-auto">
            Solo lectura
          </Badge>
        ) : (
          vista === "comunicados" &&
          !editorAbierto && (
            <Button icon={<Plus className="h-4 w-4" />} onClick={abrirEditor}>
              Nuevo comunicado
            </Button>
          )
        )}
      </div>

      {vista === "comunicados" ? (
        <TabPanel idPrefix={ID_TABS} id="comunicados" className="space-y-4">
          {enviado && (
            <Alert tone="success" onDismiss={() => setEnviado(null)}>
              «{enviado.contenido.titulo}» quedó en cola para {plural(enviado.cantidad, "persona", "personas")}. La
              entrega se actualiza abajo.
            </Alert>
          )}
          {editorAbierto && !isAuditor && (
            <ComunicadoEditor cid={condominioId} onCancelar={() => setEditorAbierto(false)} onEnviado={alEnviar} />
          )}
          <ComunicadosLista
            cid={condominioId}
            isAuditor={isAuditor}
            version={version}
            onNuevo={isAuditor || editorAbierto ? undefined : abrirEditor}
            onIrAEntrega={() => setVista("entrega")}
          />
        </TabPanel>
      ) : (
        <TabPanel idPrefix={ID_TABS} id="entrega">
          <EntregaCorreo
            cid={condominioId}
            isAuditor={isAuditor}
            notificaciones={notificaciones}
            loading={loading}
            alertas={alertas}
            onActualizada={onActualizada}
          />
        </TabPanel>
      )}
    </div>
  );
}
