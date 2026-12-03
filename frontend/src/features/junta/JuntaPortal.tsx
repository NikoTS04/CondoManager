"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useAuth } from "@/context/AuthContext";
import { MoneyAmount } from "@/components/domain/MoneyAmount";
import { ConsultaResultadoPago } from "@/components/domain/ResultadoPago";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Field, Textarea } from "@/components/ui/Field";
import { PageHeader } from "@/components/ui/PageHeader";
import { ComunicadosSection, type VistaComunicados } from "@/features/junta/ComunicadosSection";
import { ConciliacionSection } from "@/features/junta/ConciliacionSection";
import { CuotasSection } from "@/features/junta/CuotasSection";
import { AsistenteEmision } from "@/features/junta/AsistenteEmision";
import { distribucionValida } from "@/features/junta/calculos";
import { useCuotasPeriodo } from "@/features/junta/useCuotasPeriodo";
import { EstructuraCondominio } from "@/features/junta/EstructuraCondominio";
import { ExcepcionesSection } from "@/features/junta/ExcepcionesSection";
import { IncidenciasSection } from "@/features/junta/IncidenciasSection";
import { JuntaNav, JUNTA_NAV_ITEMS, type JuntaSection } from "@/features/junta/JuntaNav";
import { MorasSection } from "@/features/junta/MorasSection";
import { PresupuestoMensual, type PresupuestoAprobado } from "@/features/junta/PresupuestoMensual";
import { ResumenSection } from "@/features/junta/ResumenSection";
import ConfiguracionCondominio from "@/features/junta/ConfiguracionCondominio";
import { SaludAlertasSection } from "@/features/junta/SaludAlertasSection";
import { UsuariosSection } from "@/features/junta/UsuariosSection";
import { ProveedoresSection } from "@/features/junta/ProveedoresSection";
import { EgresosSection } from "@/features/junta/EgresosSection";
import { ReportesSection } from "@/features/junta/ReportesSection";
import { AreasSection } from "@/features/junta/AreasSection";
import {
  conciliarComprobante,
  emitirLoteCuotas,
  fetchComprobantes,
  listarDepartamentos,
  departamentoParaPortal,
  fetchNotificaciones,
  listarCondominios,
  type ComprobantePago,
  type DepartamentoRegistrado,
  type NotificacionLog,
  type ResultadoRevisionPago,
} from "@/lib/api";
import { isPositiveMoney, normalizeMoney } from "@/lib/money";
import { RefreshCw } from "lucide-react";

type Confirmacion =
  | { kind: "emitir" }
  | { kind: "comprobante"; id: string; decision: "APROBADO" | "RECHAZADO" | "OBSERVADO" };

export default function JuntaPortal() {
  const { user } = useAuth();
  const isAuditor = user?.rol === "AUDITOR";
  const isSuperAdmin = user?.rol === "SUPERADMIN";
  const esJunta = user?.rol === "ADMIN_JUNTA";

  const [section, setSection] = useState<JuntaSection>("resumen");
  const [vistaComunicados, setVistaComunicados] = useState<VistaComunicados>("comunicados");
  const [comprobantes, setComprobantes] = useState<ComprobantePago[]>([]);
  const [departamentosRegistrados, setDepartamentosRegistrados] = useState<DepartamentoRegistrado[]>([]);
  const departamentos = useMemo(() => departamentosRegistrados.filter((d) => d.activo).map(departamentoParaPortal), [departamentosRegistrados]);
  const [notificaciones, setNotificaciones] = useState<NotificacionLog[]>([]);
  const [condominioActivoId, setCondominioActivoId] = useState<string | null>(null);
  const [nombreCondominio, setNombreCondominio] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [presupuesto, setPresupuesto] = useState<PresupuestoAprobado | null>(null);
  const [periodoCuotas, setPeriodoCuotas] = useState(new Date().toISOString().slice(0, 7));
  const { consulta: consultaCuotas, recargar: recargarCuotas, emitido: cuotasEmitidas, marcarEmitido } = useCuotasPeriodo(presupuesto, condominioActivoId, periodoCuotas);
  const presupuestoVigente = useRef(presupuesto);
  presupuestoVigente.current = presupuesto;
  const [feedback, setFeedback] = useState<string | null>(null);
  const [feedbackTone, setFeedbackTone] = useState<"success" | "danger" | "warning" | "info">("success");
  const [feedbackCode, setFeedbackCode] = useState<string | undefined>();
  const [recibo, setRecibo] = useState<{ id: string; data?: ResultadoRevisionPago } | null>(null);
  const [confirmacion, setConfirmacion] = useState<Confirmacion | null>(null);
  const [motivo, setMotivo] = useState("");
  const [errorMotivo, setErrorMotivo] = useState<string | null>(null);
  const [notas, setNotas] = useState("");
  const [busy, setBusy] = useState(false);
  const accionEnCurso = useRef(false);
  const cargaActual = useRef(0);
  const revisionContexto = useRef(0);
  const contextoActual = useRef(condominioActivoId);
  contextoActual.current = condominioActivoId;

  useEffect(() => {
    const seccion = window.location.hash.slice(1);
    if (seccion === "incidencias" && esJunta) setSection(seccion);
    if (seccion === "excepciones" && (esJunta || isSuperAdmin)) setSection(seccion);
  }, [esJunta, isSuperAdmin]);

  function navegar(destino: JuntaSection, vista: VistaComunicados = "comunicados") {
    setSection(destino);
    setVistaComunicados(vista);
    if (destino === "cuotas") void recargarCuotas();
    const usaAncla = destino === "incidencias" || destino === "excepciones";
    if (usaAncla || ["#incidencias", "#excepciones"].includes(window.location.hash)) {
      const url = new URL(window.location.href);
      url.hash = usaAncla ? destino : "";
      window.history.replaceState(window.history.state, "", url);
    }
  }

  const loadData = useCallback(async () => {
    if (contextoActual.current !== condominioActivoId) return;
    const solicitud = ++cargaActual.current;
    setLoading(true);
    setLoadError(null);

    try {
      // shortcut: los contadores usan la página CON-24; sustituirlos por agregados para totales globales.
      const [nuevosComprobantes, nuevosDepartamentos, nuevasNotificaciones] = await Promise.all([
        condominioActivoId ? fetchComprobantes(condominioActivoId) : Promise.resolve([]),
        condominioActivoId ? listarDepartamentos(condominioActivoId) : Promise.resolve([]),
        condominioActivoId ? fetchNotificaciones(condominioActivoId) : Promise.resolve([]),
      ]);
      if (solicitud !== cargaActual.current) return;
      setComprobantes(nuevosComprobantes);
      setDepartamentosRegistrados(nuevosDepartamentos);
      setNotificaciones(nuevasNotificaciones);
    } catch (error) {
      if (solicitud === cargaActual.current) setLoadError(error instanceof Error ? error.message : "No se pudieron cargar los datos.");
    } finally {
      if (solicitud === cargaActual.current) setLoading(false);
    }
  }, [condominioActivoId]);

  useEffect(() => {
    void loadData();
    const contador = cargaActual;
    return () => { contador.current++; };
  }, [loadData]);

  const seleccionarCondominio = useCallback((condominioId: string | null, nombre?: string | null) => {
    setNombreCondominio(condominioId ? nombre ?? null : null);
    if (contextoActual.current === condominioId) return;
    contextoActual.current = condominioId;
    revisionContexto.current++;
    cargaActual.current++;
    setDepartamentosRegistrados([]);
    setComprobantes([]);
    setNotificaciones([]);
    setCondominioActivoId(condominioId);
    setPresupuesto(null);
    setPeriodoCuotas(new Date().toISOString().slice(0, 7));
    setConfirmacion(null);
    setMotivo("");
    setNotas("");
    setRecibo(null);
    setFeedbackCode(undefined);
    setFeedback(null);
    setBusy(false);
    accionEnCurso.current = false;
    if (condominioId) {
      localStorage.setItem("condo_active_id", condominioId);
    } else {
      localStorage.removeItem("condo_active_id");
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    if (user.rol !== "SUPERADMIN") {
      seleccionarCondominio(user.condominio_id, user.condominio_nombre);
      return;
    }

    let cancelado = false;
    async function resolverContextoSuperadmin() {
      const revision = revisionContexto.current;
      const guardado = localStorage.getItem("condo_active_id");
      const resultado = await listarCondominios();
      if (cancelado || revision !== revisionContexto.current) return;
      if (!resultado.ok || !resultado.data) {
        seleccionarCondominio(guardado);
        return;
      }

      const guardadoValido = resultado.data.some((item) => item.id === guardado);
      const seleccionado = guardadoValido
        ? guardado
        : resultado.data.length === 1
          ? resultado.data[0].id
          : null;
      seleccionarCondominio(seleccionado, resultado.data.find((c) => c.id === seleccionado)?.nombre);
    }

    void resolverContextoSuperadmin();
    return () => {
      cancelado = true;
    };
  }, [seleccionarCondominio, user]);

  const pendientes = useMemo(
    () => comprobantes.filter((comprobante) => comprobante.estado === "EN_REVISION"),
    [comprobantes],
  );
  const presupuestoActual = presupuesto?.condominioId === condominioActivoId && presupuesto.periodo === periodoCuotas ? presupuesto : null;
  const alicuotasValidas = distribucionValida(
    departamentos.map((departamento) => departamento.coeficiente),
  );
  const distribucionLista = alicuotasValidas || (!!presupuesto?.tieneDetalle && consultaCuotas.proyeccion !== null);
  const navActual = JUNTA_NAV_ITEMS.find((item) => item.id === section);

  const revisionPresupuesto = revisionContexto.current;
  const manejarPeriodo = useCallback((nuevoPeriodo: string) => {
    if (revisionContexto.current !== revisionPresupuesto || contextoActual.current !== condominioActivoId) return;
    setPeriodoCuotas(nuevoPeriodo);
    setPresupuesto((actual) => actual?.periodo === nuevoPeriodo ? actual : null);
    setConfirmacion((actual) => actual?.kind === "emitir" ? null : actual);
  }, [condominioActivoId, revisionPresupuesto]);
  const manejarPresupuestoAprobado = useCallback((nuevoPresupuesto: PresupuestoAprobado | null) => {
    if (revisionContexto.current !== revisionPresupuesto || contextoActual.current !== condominioActivoId) return;
    if (nuevoPresupuesto && nuevoPresupuesto.condominioId !== condominioActivoId) return;
    setPresupuesto(nuevoPresupuesto);
    setFeedback(null);
  }, [condominioActivoId, revisionPresupuesto]);

  function solicitarEmision(event: FormEvent) {
    event.preventDefault();
    if (cuotasEmitidas || consultaCuotas.estado !== "LISTO" || !consultaCuotas.datos || busy) return;
    if (!presupuestoActual || presupuestoActual.condominioId !== condominioActivoId) {
      setFeedbackTone("danger");
      setFeedback("Aprueba el presupuesto antes de emitir las cuotas.");
      return;
    }
    if (!isPositiveMoney(presupuestoActual.montoTotal)) {
      setFeedbackTone("danger");
      setFeedback("El total aprobado debe ser un monto mayor que cero.");
      return;
    }
    setPresupuesto({
      ...presupuestoActual,
      montoTotal: normalizeMoney(presupuestoActual.montoTotal),
    });
    setConfirmacion({ kind: "emitir" });
  }

  async function confirmarAccion() {
    if (!confirmacion || accionEnCurso.current || !condominioActivoId || contextoActual.current !== condominioActivoId) return;
    const revisionAccion = revisionContexto.current;
    const sigueEnContexto = () => revisionContexto.current === revisionAccion && (
      confirmacion.kind !== "emitir" || (presupuestoVigente.current?.id === presupuestoActual?.id && presupuestoVigente.current?.periodo === presupuestoActual?.periodo)
    );
    if (
      confirmacion.kind === "comprobante" &&
      confirmacion.decision !== "APROBADO" &&
      !motivo.trim()
    ) {
      setFeedbackTone("danger");
      setErrorMotivo("Indica el motivo público para que el residente pueda resolverlo.");
      setFeedback("Indica el motivo para observar o rechazar el comprobante.");
      return;
    }

    accionEnCurso.current = true;
    setBusy(true);
    setFeedbackCode(undefined);
    setFeedbackTone("success");
    try {
      if (confirmacion.kind === "emitir" && presupuestoActual) {
        const actual = await recargarCuotas();
        if (!sigueEnContexto()) return;
        if (!actual || actual.condominio_id !== presupuestoActual.condominioId || actual.periodo !== presupuestoActual.periodo) {
          setFeedbackTone("warning");
          setFeedback("No se pudo verificar el estado del periodo. Actualiza la consulta antes de emitir.");
          return;
        }
        if (actual.emitido || cuotasEmitidas) {
          setFeedbackTone("info");
          setFeedback(`Las cuotas de ${presupuestoActual.periodo} ya fueron emitidas.`);
          return;
        }
        const resultado = await emitirLoteCuotas(
          presupuestoActual.periodo,
          presupuestoActual.condominioId,
        );
        if (!sigueEnContexto()) return;
        if (resultado.ok || resultado.errorCode === "LOTE_YA_EMITIDO") {
          marcarEmitido();
          setFeedbackTone(resultado.ok ? "success" : "info");
          setFeedback(resultado.ok
            ? `Emisión de ${presupuestoActual.periodo} completada para ${resultado.total} departamentos.`
            : `Las cuotas de ${presupuestoActual.periodo} ya fueron emitidas. Se actualizó la consulta.`);
          await recargarCuotas();
        } else if (resultado.incierto) {
          const estadoActual = await recargarCuotas();
          if (!sigueEnContexto()) return;
          setFeedbackTone("warning");
          setFeedback(estadoActual?.emitido
            ? `El periodo ${presupuestoActual.periodo} figura emitido. Consulta las cuotas registradas.`
            : "No se pudo confirmar la respuesta de emisión. Consulta el estado antes de volver a decidir.");
        } else {
          setFeedbackTone("danger");
          setFeedback(`No se pudo emitir: ${resultado.error}`);
        }
      } else if (confirmacion.kind === "comprobante") {
        const resultado = await conciliarComprobante(
          confirmacion.id,
          confirmacion.decision,
          confirmacion.decision !== "APROBADO" ? motivo.trim() : undefined,
          notas.trim() || undefined,
        );
        if (!sigueEnContexto()) return;
        if (resultado.ok) {
          setRecibo({ id: confirmacion.id, data: resultado.data });
          setFeedback("La conciliación del comprobante se actualizó correctamente.");
          await loadData();
          await recargarCuotas();
        } else {
          setFeedbackTone(resultado.incierto ? "warning" : "danger");
          setFeedbackCode(resultado.errorCode);
          setFeedback(resultado.incierto
            ? "No se pudo confirmar la respuesta. El pago podría estar revisado; consulta su resultado antes de volver a decidir."
            : resultado.error);
          if (resultado.incierto || resultado.status === 409) setRecibo({ id: confirmacion.id });
        }
      }
    } catch (error) {
      if (sigueEnContexto()) {
        setFeedbackTone("danger");
        setFeedback(error instanceof Error ? error.message : "No se pudo completar la acción.");
      }
    } finally {
      if (sigueEnContexto()) {
        setBusy(false);
        accionEnCurso.current = false;
        setConfirmacion(null);
        setMotivo("");
        setNotas("");
      }
    }
  }

  const seccionTitulo = navActual?.label ?? "Resumen";
  const cargaIndependiente =
    section === "resumen" ||
    section === "incidencias" ||
    section === "excepciones" ||
    section === "proveedores" || section === "egresos" || section === "reportes";
  const comprobanteConfirmado = confirmacion?.kind === "comprobante"
    ? comprobantes.find((comprobante) => comprobante.id === confirmacion.id)
    : undefined;

  return (
    <div className="space-y-6">
      {isAuditor && (
        <div className="rounded-xl border border-audit-200 bg-audit-50 p-4 text-audit-800">
          <Badge tone="audit">Solo lectura</Badge>
          <p className="mt-2 text-sm">
            Las acciones de escritura no están disponibles en modo auditor.
          </p>
        </div>
      )}

      <div className="md:grid md:grid-cols-[64px_minmax(0,1fr)] md:gap-6 lg:grid-cols-[216px_minmax(0,1fr)] lg:gap-8">
        <aside className="mb-4 md:mb-0 md:border-r md:border-line md:pr-3 lg:pr-5">
          <div className="md:sticky md:top-6">
            <p className="mb-4 hidden px-3 text-sm font-semibold lg:block">{isAuditor ? "Consulta de auditoría" : "Administración"}</p>
            <JuntaNav
              section={section}
              isSuperAdmin={isSuperAdmin}
              isAuditor={isAuditor}
              pendientes={loadError || loading ? 0 : pendientes.length}
              onNavigate={navegar}
            />
          </div>
        </aside>

        <div id="main-content" className="min-w-0 space-y-6">
          <PageHeader
            title={seccionTitulo}
            description={section === "excepciones" && isSuperAdmin ? "Tareas automáticas globales." : condominioActivoId ? nombreCondominio ?? "Condominio seleccionado" : "Selecciona un condominio en Configuración para consultar sus datos."}
            actions={!cargaIndependiente && (
              <Button variant="secondary" loading={loading} onClick={() => { void loadData(); void recargarCuotas(); }} icon={<RefreshCw className="h-4 w-4" aria-hidden />}>Actualizar</Button>
            )}
          />
          {loadError && !cargaIndependiente && (
            <Alert
              tone="danger"
              title="No se pudieron cargar los datos"
              action={(
                <Button variant="secondary" onClick={() => void loadData()}>
                  Reintentar
                </Button>
              )}
            >
              {loadError}
            </Alert>
          )}
          {feedback && !cargaIndependiente && (
            <Alert
              key={`${feedbackTone}:${feedback}`}
              tone={feedbackTone}
              code={feedbackCode}
              title="Resultado"
              onDismiss={() => setFeedback(null)}
            >
              {feedback}
            </Alert>
          )}

          {section === "conciliacion" && recibo && (
            <ConsultaResultadoPago key={`${condominioActivoId}:${recibo.id}`} comprobanteId={recibo.id}
              inicial={recibo.data} onClose={() => setRecibo(null)} />
          )}

          {section === "resumen" && condominioActivoId && (
            <ResumenSection
              key={condominioActivoId}
              cid={condominioActivoId}
              onNavigate={(destino, periodo) => {
                if (periodo) setPeriodoCuotas(periodo);
                navegar(destino);
              }}
            />
          )}
          {section === "configuracion" && isSuperAdmin && (
            <ConfiguracionCondominio
              puedeEditar={isSuperAdmin}
              condominioActivoId={condominioActivoId}
              onCondominioSeleccionado={seleccionarCondominio}
            />
          )}
          {section === "estructura" && (
            <EstructuraCondominio
              key={condominioActivoId ?? "sin-condominio"}
              condominioId={condominioActivoId}
              departamentos={departamentosRegistrados}
              soloLectura={isAuditor}
              cargando={loading}
              onActualizar={loadData}
            />
          )}
          {section === "usuarios" && !isAuditor && (
            <UsuariosSection key={condominioActivoId ?? "sin-condominio"} condominioId={condominioActivoId} esSuperAdmin={isSuperAdmin} usuarioActualId={user?.id ?? ""} />
          )}
          {section === "areas" && (
            <AreasSection key={condominioActivoId ?? "sin-condominio"} condominioId={condominioActivoId} soloLectura={isAuditor} />
          )}
          {section === "presupuesto" && (
            <>
              <AsistenteEmision
                paso={presupuesto ? 2 : 1}
                presupuestoAprobado={presupuesto !== null}
                distribucionAprobada={distribucionLista}
                cuotasEmitidas={cuotasEmitidas}
              />
              <PresupuestoMensual
                periodoInicial={periodoCuotas}
                key={condominioActivoId ?? "sin-condominio"}
                condominioId={condominioActivoId}
                nombreCondominio={nombreCondominio}
                puedeEditar={user?.rol === "ADMIN_JUNTA" || user?.rol === "SUPERADMIN"}
                onCambioAprobado={manejarPresupuestoAprobado}
                onCambioPeriodo={manejarPeriodo}
              />
            </>
          )}
          {section === "cuotas" && (
            <>
              <AsistenteEmision
                paso={!presupuesto ? 1 : distribucionLista ? 3 : 2}
                presupuestoAprobado={presupuesto !== null}
                distribucionAprobada={distribucionLista}
                cuotasEmitidas={cuotasEmitidas}
              />
              <CuotasSection
                departamentos={departamentos}
                periodo={periodoCuotas}
                presupuesto={presupuestoActual}
                consulta={consultaCuotas}
                emitido={cuotasEmitidas}
                onActualizar={() => void recargarCuotas()}
                isAuditor={isAuditor}
                busy={busy}
                onEmit={solicitarEmision}
              />
            </>
          )}
          {section === "conciliacion" && !loadError && condominioActivoId && (
            <ConciliacionSection
              key={condominioActivoId}
              condominioId={condominioActivoId}
              loading={loading}
              comprobantes={comprobantes}
              departamentos={departamentosRegistrados}
              isAuditor={isAuditor}
              busy={busy}
              onResultado={(id) => setRecibo({ id })}
              onDecide={(id, decision) => {
                setMotivo("");
                setErrorMotivo(null);
                setNotas("");
                setFeedback(null);
                setRecibo(null);
                setConfirmacion({ kind: "comprobante", id, decision });
              }}
            />
          )}
          {section === "moras" && !loadError && condominioActivoId && (
            <MorasSection
              departamentos={departamentosRegistrados}
              loading={loading}
            />
          )}
          {section === "proveedores" && condominioActivoId && (
            <ProveedoresSection
              key={condominioActivoId}
              condominioId={condominioActivoId}
              esSuperAdmin={isSuperAdmin}
            />
          )}
          {section === "egresos" && condominioActivoId && (
            <EgresosSection key={condominioActivoId} cid={condominioActivoId} soloLectura={isAuditor} />
          )}
          {section === "reportes" && condominioActivoId && (
            <ReportesSection key={condominioActivoId} cid={condominioActivoId} soloLectura={isAuditor} />
          )}
          {section === "incidencias" && esJunta && condominioActivoId && (
            <IncidenciasSection key={condominioActivoId} />
          )}
          {section === "excepciones" && (isSuperAdmin || (esJunta && condominioActivoId)) && (
            <ExcepcionesSection key={isSuperAdmin ? "global" : condominioActivoId} onRevisarCorreo={() => navegar("comunicados", "entrega")} />
          )}
          {section === "salud" && (
            <SaludAlertasSection
              key={`${condominioActivoId ?? "global"}:${user?.rol}`}
              esSuperAdmin={isSuperAdmin}
              condominioId={condominioActivoId}
            />
          )}
          {section === "comunicados" && (
            <ComunicadosSection
              key={condominioActivoId ?? "sin-condominio"}
              loading={loading}
              notificaciones={notificaciones}
              condominioId={condominioActivoId}
              isAuditor={isAuditor}
              onActualizada={() => void loadData()}
              vistaInicial={vistaComunicados}
            />
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmacion !== null}
        title={tituloConfirmacion(confirmacion)}
        confirmLabel={etiquetaConfirmacion(confirmacion)}
        tone={confirmacion?.kind === "comprobante" && confirmacion.decision === "RECHAZADO"
          ? "danger"
          : "primary"}
        loading={busy}
        onCancel={() => {
          if (busy && confirmacion?.kind === "comprobante") return;
          setConfirmacion(null);
          setMotivo("");
          setNotas("");
        }}
        onConfirm={() => void confirmarAccion()}
      >
        {confirmacion?.kind === "emitir" && presupuesto && (
          <p>
            Se emitirán cuotas por un total de{" "}
            <MoneyAmount value={presupuesto.montoTotal} moneda={presupuesto.moneda} />{" "}
            para el periodo {presupuesto.periodo}, distribuidas entre {departamentos.length} departamentos.
          </p>
        )}
        {confirmacion?.kind === "comprobante" && (
          <div className="space-y-3">
            <p>
              Comprobante del departamento {departamentosRegistrados.find((d) => d.id === comprobanteConfirmado?.departamento_id)?.numero ?? "—"}: {" "}
              {comprobanteConfirmado
                ? <MoneyAmount value={comprobanteConfirmado.monto} />
                : "—"}. La decisión actualizará su estado contable.
            </p>
            {confirmacion.decision !== "APROBADO" && (
              <Field label="Motivo de la observación o rechazo" required error={errorMotivo}>
                <Textarea
                  autoFocus
                  value={motivo}
                   onChange={(event) => { setMotivo(event.target.value); setErrorMotivo(null); }}
                   maxLength={2000}
                  rows={3}
                />
              </Field>
            )}
            <Field label="Notas internas (opcional)" hint="Solo para la administración. No reemplazan el motivo público.">
              <Textarea value={notas} onChange={(event) => setNotas(event.target.value)} maxLength={2000} rows={2} />
            </Field>
          </div>
        )}
      </ConfirmDialog>
    </div>
  );
}

function tituloConfirmacion(confirmacion: Confirmacion | null) {
  if (!confirmacion) return "Confirmar acción";
  if (confirmacion.kind === "emitir") return "Emitir cuotas";
  return confirmacion.decision === "APROBADO" ? "Aprobar comprobante" : confirmacion.decision === "OBSERVADO" ? "Observar comprobante" : "Rechazar comprobante";
}

function etiquetaConfirmacion(confirmacion: Confirmacion | null) {
  if (!confirmacion) return "Confirmar";
  if (confirmacion.kind === "emitir") return "Emitir cuotas";
  return confirmacion.decision === "APROBADO" ? "Aprobar comprobante" : confirmacion.decision === "OBSERVADO" ? "Observar comprobante" : "Rechazar comprobante";
}
