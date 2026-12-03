"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import AccessDenied from "@/components/layout/AccessDenied";
import RoleGuard from "@/components/RoleGuard";
import { seleccionarUnidad } from "@/lib/session";
import {
  type AreaComun,
  type Departamento,
  type Reserva,
  type ComprobantePago,
  type Solvencia,
  fetchAreasComunes,
  fetchDepartamentos,
  fetchReservas,
  fetchComprobantes,
  fetchSolvencia,
} from "@/lib/api";
import { SolvenciaBanner } from "@/components/domain/SolvenciaBanner";
import { SkeletonList, Spinner } from "@/components/ui/Feedback";
import { TabPanel } from "@/components/ui/Tabs";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { AvisosList } from "@/features/residente/AvisosList";
import { EstadoCuenta } from "@/features/residente/EstadoCuenta";
import { BalancesPublicados } from "@/features/residente/BalancesPublicados";
import { IncidenciasResidente } from "@/features/residente/MisReportes";
import {
  ResidenteNav,
  type ResidenteTab,
  ResidenteHeader,
  ResumenCuenta,
  ReportarPagoForm,
  ComprobantesList,
  ReservarAreaForm,
  MisReservasList,
  AgendaAmbientes,
} from "@/features/residente";

function ResidenteContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const dptoParam = searchParams.get("dpto");
  const { user, activeDepartment, setActiveDepartment } = useAuth();

  const [departamentosRecibidos, setDepartamentos] = useState<Departamento[]>([]);
  const departamentos = useMemo(() => departamentosRecibidos.filter((d) => d.activo !== false &&
    (user?.rol !== "RESIDENTE" || user.departamentos.some((v) => v.es_activo && v.departamento_id === d.id))),
    [departamentosRecibidos, user]);
  const departamentoId = user ? seleccionarUnidad(user, dptoParam, activeDepartment, departamentos.map((d) => d.id)) : "";
  const [contextoId] = useState(() => user?.condominio_id ||
    (user?.rol === "SUPERADMIN" ? localStorage.getItem("condo_active_id") : null));
  const [activeTab, setActiveTab] = useState<ResidenteTab>(() =>
    searchParams.get("seccion") === "reservas"
      ? "reservas"
      : user?.rol === "RESIDENTE" && searchParams.get("seccion") === "incidencias" ? "incidencias" : "cuenta"
  );

  const [areas, setAreas] = useState<AreaComun[]>([]);
  const [reservas, setReservas] = useState<Reserva[]>([]);
  const [comprobantes, setComprobantes] = useState<ComprobantePago[]>([]);

  // Estados de carga y error por recurso independiente
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [loadingReservas, setLoadingReservas] = useState(false);
  const [loadingComprobantes, setLoadingComprobantes] = useState(false);
  const [loadingAreas, setLoadingAreas] = useState(false);
  const [revisionCalendario, setRevisionCalendario] = useState(0);

  const [errorDeptos, setErrorDeptos] = useState<string | null>(null);
  const [errorAreas, setErrorAreas] = useState<string | null>(null);
  const [errorReservas, setErrorReservas] = useState<string | null>(null);
  const [errorComprobantes, setErrorComprobantes] = useState<string | null>(null);

  const loadData = useCallback(async (isCancelled?: () => boolean) => {
    setLoadingInitial(true);
    setErrorDeptos(null);
    setErrorAreas(null);
    setErrorReservas(null);
    setErrorComprobantes(null);
    setDepartamentos([]);
    setAreas([]);
    setReservas([]);
    setComprobantes([]);
    if (!contextoId) {
      setErrorDeptos("Selecciona primero un condominio en el portal de Junta.");
      setLoadingInitial(false);
      return;
    }

    const [deptosRes, areasRes, reservasRes, compsRes] = await Promise.allSettled([
      fetchDepartamentos(contextoId),
      fetchAreasComunes(contextoId),
      fetchReservas(undefined, undefined, contextoId),
      fetchComprobantes(contextoId),
    ]);

    if (isCancelled && isCancelled()) return;

    if (deptosRes.status === "fulfilled") {
      setDepartamentos(deptosRes.value);
    } else {
      setErrorDeptos("No pudimos cargar los datos de los departamentos.");
    }

    if (areasRes.status === "fulfilled") {
      setAreas(areasRes.value);
    } else {
      setErrorAreas("No pudimos cargar los espacios comunes.");
    }

    if (reservasRes.status === "fulfilled") {
      setReservas(reservasRes.value);
    } else {
      setErrorReservas("No pudimos cargar las reservas.");
    }

    if (compsRes.status === "fulfilled") {
      setComprobantes(compsRes.value);
    } else {
      setErrorComprobantes("No pudimos cargar los comprobantes.");
    }

    setLoadingInitial(false);
  }, [contextoId]);

  const reloadReservas = useCallback(async () => {
    setRevisionCalendario((r) => r + 1);
    setLoadingReservas(true);
    setErrorReservas(null);
    try {
      const data = await fetchReservas(undefined, undefined, contextoId);
      setReservas(data);
    } catch {
      setErrorReservas("No pudimos actualizar las reservas.");
    } finally {
      setLoadingReservas(false);
    }
  }, [contextoId]);

  const reloadComprobantes = useCallback(async () => {
    setLoadingComprobantes(true);
    setErrorComprobantes(null);
    try {
      const data = await fetchComprobantes(contextoId);
      setComprobantes(data);
    } catch {
      setErrorComprobantes("No pudimos actualizar los comprobantes.");
    } finally {
      setLoadingComprobantes(false);
    }
  }, [contextoId]);

  const reloadAreas = useCallback(async () => {
    setLoadingAreas(true);
    setErrorAreas(null);
    try {
      const data = await fetchAreasComunes(contextoId);
      setAreas(data);
    } catch {
      setErrorAreas("No pudimos actualizar los espacios comunes.");
    } finally {
      setLoadingAreas(false);
    }
  }, [contextoId]);

  useEffect(() => {
    let cancelled = false;
    void loadData(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [loadData]);

  useEffect(() => {
    if (departamentoId) {
      if (departamentoId !== activeDepartment) setActiveDepartment(departamentoId);
      if (dptoParam && dptoParam !== departamentoId) router.replace(`/residente?dpto=${departamentoId}`);
    }
  }, [departamentoId, activeDepartment, dptoParam, setActiveDepartment, router]);

  function handleSelectDepartamento(id: string) {
    if (!user || seleccionarUnidad(user, id, null, departamentos.map((d) => d.id)) !== id) return;
    router.replace(`/residente?dpto=${id}`);
  }

  const deptoActual =
    departamentos.find((d) => d.id === departamentoId) ?? null;

  const estaEnMora = deptoActual?.estado_financiero === "EN_MORA";
  const actualizarSolvencia = useCallback((solvencia: Solvencia) => {
    setDepartamentos((actuales) => actuales.map((depto) => depto.id === solvencia.departamento_id
      ? { ...depto, deuda_vencida: solvencia.saldo_vencido, estado_financiero: solvencia.habilitado_reservas ? "AL_DIA" : "EN_MORA" }
      : depto));
  }, []);
  const actualizarPagos = useCallback(() => {
    void reloadComprobantes();
    void reloadReservas();
    if (departamentoId) void fetchSolvencia(departamentoId).then(actualizarSolvencia).catch(() => {});
  }, [reloadComprobantes, reloadReservas, departamentoId, actualizarSolvencia]);

  return (
    <div className="space-y-6 pb-24 sm:pb-8">
      {/* Encabezado con selector de departamento */}
      <ResidenteHeader
        depto={deptoActual}
        departamentos={departamentos}
        onSelectDepartamento={handleSelectDepartamento}
        user={user}
      />

      {/* Error de departamentos si falló la carga */}
      {!loadingInitial && !errorDeptos && departamentos.length === 0 && (
        <Alert tone="info" title="Sin departamentos vinculados">
          La administración debe registrar un vínculo activo para que puedas consultar tu unidad y realizar operaciones.
        </Alert>
      )}
      {errorDeptos && (
        <Alert
          tone="danger"
          title="No pudimos cargar la información de tu departamento"
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void loadData()}
            >
              Reintentar
            </Button>
          }
        >
          {errorDeptos}
        </Alert>
      )}

      {/* Solo mostrar SolvenciaBanner si el departamento está confirmado por backend */}
      {["reservas", "pagos", "avisos"].includes(activeTab) && deptoActual && !loadingInitial && !errorDeptos && deptoActual.estado_financiero !== "OBSERVADO" && (
        <SolvenciaBanner
          solvente={deptoActual.estado_financiero === "AL_DIA"}
          deudaVencida={deptoActual.deuda_vencida}
          onReportarPago={() => setActiveTab("pagos")}
        />
      )}

      {/* Navegación responsiva: Tabs en sm+ y barra inferior fija en móvil */}
      <ResidenteNav activeTab={activeTab} onChangeTab={setActiveTab} mostrarIncidencias={user?.rol === "RESIDENTE"} />

      <TabPanel idPrefix="residente" id={activeTab}>
      {/* Contenido según la pestaña activa */}
      {activeTab === "reservas" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-1">
            {loadingInitial ? <Spinner label="Cargando formulario de reserva…" /> : (
            <ReservarAreaForm
              key={departamentoId}
              revisionExterna={revisionCalendario}
              areas={areas}
              condominioId={contextoId}
              departamentoId={departamentoId}
              estaEnMora={estaEnMora}
              deudaVencida={deptoActual?.deuda_vencida}
              errorAreas={errorAreas}
              onRetryAreas={reloadAreas}
              onSuccess={reloadReservas}
              onGoToPagos={() => setActiveTab("pagos")}
              onSolvenciaActualizada={actualizarSolvencia}
            />
            )}
          </div>
          <div className="lg:col-span-2 space-y-6">
            <AgendaAmbientes
              areas={areas}
              condominioId={contextoId}
              revisionExterna={revisionCalendario}
            />
            <MisReservasList
              reservas={reservas.filter((r) => r.departamento_id === departamentoId)}
              areas={areas}
              departamentoId={departamentoId}
              loading={loadingInitial || loadingReservas || loadingAreas}
              error={errorReservas}
              errorAreas={errorAreas}
              onRetry={reloadReservas}
              onRetryAreas={reloadAreas}
              onReservaCancelled={reloadReservas}
            />
          </div>
        </div>
      )}

      {activeTab === "pagos" && (
        <div className="grid gap-6 xl:grid-cols-2">
          <div>
            {loadingInitial ? <Spinner label="Cargando formulario de pago…" /> : (
            <ReportarPagoForm
              key={departamentoId}
              departamentoId={departamentoId}
              onSuccess={actualizarPagos}
              comprobantesExistentes={comprobantes}
            />
            )}
          </div>
          <div>
            <ComprobantesList
              comprobantes={comprobantes}
              departamentoId={departamentoId}
              loading={loadingInitial || loadingComprobantes}
              error={errorComprobantes}
              onRetry={reloadComprobantes}
            />
          </div>
        </div>
      )}

      {activeTab === "avisos" && contextoId && departamentoId && (
        <AvisosList condominioId={contextoId} departamentoId={departamentoId} />
      )}

      {activeTab === "incidencias" && user?.rol === "RESIDENTE" && (
        <IncidenciasResidente key={departamentoId} departamentoId={departamentoId} departamento={deptoActual} cargandoDepartamento={loadingInitial} />
      )}

      {activeTab === "cuenta" && (
        <>
          {contextoId && user?.departamentos.some((v) => v.es_activo &&
            ["PROPIETARIO_TITULAR", "COPROPIETARIO"].includes(v.tipo_relacion)) &&
            <BalancesPublicados key={contextoId} cid={contextoId} />}
          {deptoActual ? (
            <div className="space-y-6">
            <ResumenCuenta
              depto={deptoActual}
              loading={loadingInitial}
              error={errorDeptos}
              onRetry={() => void loadData()}
              onReportarPago={() => setActiveTab("pagos")}
              onReservar={() => setActiveTab("reservas")}
            />
            {!loadingInitial && !errorDeptos && <EstadoCuenta key={departamentoId} departamentoId={departamentoId} />}
            </div>
          ) : loadingInitial ? <SkeletonList rows={3} label="Cargando tu cuenta…" /> : (
            <Alert
              tone="warning"
              title="Información de cuenta no disponible"
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => void loadData()}
                >
                  Reintentar
                </Button>
              }
            >
              No se pudo asociar la cuenta de este departamento con los registros del condominio.
            </Alert>
          )}
        </>
      )}
      </TabPanel>
    </div>
  );
}

function AccesoResidente() {
  const reservas = useSearchParams().get("seccion") === "reservas";
  return <AccessDenied loginHref={reservas ? "/login?seccion=reservas" : "/login"} />;
}

export default function ResidentePage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-64 items-center justify-center p-8">
          <Spinner label="Cargando Portal de Residentes…" />
        </div>
      }
    >
      <RoleGuard allowedRoles={["RESIDENTE", "ADMIN_JUNTA", "SUPERADMIN"]} fallback={<AccesoResidente />}>
        <ResidenteContent />
      </RoleGuard>
    </Suspense>
  );
}
