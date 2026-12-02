"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  consultarCoberturasPago, listarCanalesPago, listarCargosIncidencias,
  listarCuotasPendientes, listarReservasPendientes,
  type CanalPago, type CargoIncidencia, type CoberturaPago,
  type CuotasPendientes, type ReservaPendientePago,
} from "@/lib/api";

interface DatosPago {
  cuotas: CuotasPendientes | null; cargos: CargoIncidencia[]; reservas: ReservaPendientePago[];
  canales: CanalPago[]; coberturas: CoberturaPago[];
  errores: { cuotas?: string; cargos?: string; reservas?: string; cobertura?: string; canales?: string };
}

const vacios = (): DatosPago => ({ cuotas: null, cargos: [], reservas: [], canales: [], coberturas: [], errores: {} });

export function useDatosPago(departamentoId: string) {
  const [datos, setDatos] = useState<DatosPago>(vacios);
  const [cargando, setCargando] = useState(true);
  const control = useRef<AbortController | null>(null);
  const vigente = useRef(true);
  const hayCobertura = useRef(false);

  const recargar = useCallback(async () => {
    control.current?.abort();
    const actual = new AbortController();
    control.current = actual;
    if (!departamentoId) {
      setDatos({ ...vacios(), errores: { cobertura: "Selecciona una unidad vinculada." } });
      setCargando(false);
      return;
    }
    const [cuotas, cargos, reservas, cobertura, canales] = await Promise.allSettled([
      listarCuotasPendientes(departamentoId, actual.signal),
      listarCargosIncidencias(departamentoId, actual.signal),
      listarReservasPendientes(departamentoId, actual.signal),
      consultarCoberturasPago(departamentoId, actual.signal),
      listarCanalesPago(actual.signal),
    ]);
    if (!vigente.current || actual.signal.aborted) return;
    const coberturaValida = cobertura.status === "fulfilled" && cobertura.value.departamento_id === departamentoId;
    if (coberturaValida) hayCobertura.current = cobertura.value.coberturas.length > 0;
    setDatos((anterior) => ({
      cuotas: cuotas.status === "fulfilled" && cuotas.value.departamento_id === departamentoId ? cuotas.value : anterior.cuotas,
      cargos: cargos.status === "fulfilled" ? cargos.value : anterior.cargos,
      reservas: reservas.status === "fulfilled" ? reservas.value : anterior.reservas,
      coberturas: coberturaValida ? cobertura.value.coberturas : anterior.coberturas,
      canales: canales.status === "fulfilled" ? canales.value : anterior.canales,
      errores: {
        ...(cuotas.status === "rejected" || cuotas.value.departamento_id !== departamentoId ? { cuotas: "No pudimos consultar tus cuotas pendientes." } : {}),
        ...(cargos.status === "rejected" ? { cargos: "No pudimos consultar los cargos de incidencias." } : {}),
        ...(reservas.status === "rejected" ? { reservas: "No pudimos consultar tus reservas por pagar." } : {}),
        ...(!coberturaValida ? { cobertura: "No pudimos verificar los pagos en revisión. Actualiza antes de pagar." } : {}),
        ...(canales.status === "rejected" ? { canales: "No pudimos consultar los canales de pago." } : {}),
      },
    }));
    setCargando(false);
  }, [departamentoId]);

  useEffect(() => {
    vigente.current = true;
    setDatos(vacios());
    setCargando(true);
    void recargar();
    const alVolver = () => { if (document.visibilityState === "visible") void recargar(); };
    const intervalo = window.setInterval(() => {
      if (document.visibilityState === "visible" && hayCobertura.current) void recargar();
    }, 20000);
    window.addEventListener("focus", alVolver);
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      vigente.current = false;
      control.current?.abort();
      window.clearInterval(intervalo);
      window.removeEventListener("focus", alVolver);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [recargar]);

  function bloquear(coberturas: CoberturaPago[]) {
    hayCobertura.current = true;
    setDatos((anterior) => ({ ...anterior, coberturas: [...anterior.coberturas, ...coberturas] }));
  }

  return { datos, cargando, recargar, bloquear };
}
