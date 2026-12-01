"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { consultarCuotasPeriodo, consultarProrrateo, type CuotasPeriodo } from "@/lib/api";
import type { PresupuestoAprobado } from "./PresupuestoMensual";

export interface ConsultaCuotas {
  estado: "SIN_PERIODO" | "CARGANDO" | "LISTO" | "ERROR";
  datos: CuotasPeriodo | null;
  proyeccion: Record<string, string> | null;
  error: string | null;
  errorProyeccion: string | null;
}

const VACIA: ConsultaCuotas = { estado: "SIN_PERIODO", datos: null, proyeccion: null, error: null, errorProyeccion: null };

export function useCuotasPeriodo(presupuesto: PresupuestoAprobado | null, cid: string | null, periodo: string) {
  const objetivo = presupuesto?.condominioId === cid && presupuesto.periodo === periodo ? presupuesto : null;
  const id = objetivo?.id;
  const version = objetivo?.version;
  const detalle = objetivo?.tieneDetalle;
  const clave = cid && /^\d{4}-(0[1-9]|1[0-2])$/.test(periodo) ? `${cid}:${periodo}:${id}:${version}` : "";
  const actual = useRef(clave);
  actual.current = clave;
  const solicitud = useRef(0);
  const [resultado, setResultado] = useState<{ clave: string; consulta: ConsultaCuotas }>({ clave: "", consulta: VACIA });
  const [confirmado, setConfirmado] = useState("");

  const recargar = useCallback(async (): Promise<CuotasPeriodo | null> => {
    const numero = ++solicitud.current;
    if (!cid || !/^\d{4}-(0[1-9]|1[0-2])$/.test(periodo)) return null;
    const vigente = () => numero === solicitud.current && actual.current === clave;
    setResultado({ clave, consulta: { ...VACIA, estado: "CARGANDO" } });
    try {
      const datos = await consultarCuotasPeriodo(cid, periodo);
      if (!vigente()) return null;
      if (datos.condominio_id !== cid || datos.periodo !== periodo || typeof datos.emitido !== "boolean" || !Array.isArray(datos.cuotas)) {
        throw new Error("La respuesta de cuotas no corresponde al periodo consultado.");
      }
      if (datos.emitido) setConfirmado(clave);
      let proyeccion: Record<string, string> | null = null;
      let errorProyeccion: string | null = null;
      if (!datos.emitido && detalle && id) {
        try {
          const reporte = await consultarProrrateo(id);
          if (!reporte.cuotas || reporte.estado !== "APROBADO" || reporte.version !== version) throw new Error("Recarga el presupuesto: su prorrateo aprobado no está disponible en la versión actual.");
          proyeccion = reporte.cuotas;
        } catch (cause) {
          errorProyeccion = cause instanceof Error ? cause.message : "No se pudo consultar el prorrateo aprobado.";
        }
      }
      if (!vigente()) return null;
      setResultado({ clave, consulta: { estado: "LISTO", datos, proyeccion, error: null, errorProyeccion } });
      return datos;
    } catch (cause) {
      if (vigente()) setResultado({ clave, consulta: { ...VACIA, estado: "ERROR", error: cause instanceof Error ? cause.message : "No se pudo consultar la emisión del periodo." } });
      return null;
    }
  }, [cid, periodo, id, version, detalle, clave]);

  useEffect(() => {
    const contador = solicitud;
    void recargar();
    return () => { contador.current++; };
  }, [recargar]);

  const consulta = resultado.clave === clave ? resultado.consulta : { ...VACIA, estado: clave ? "CARGANDO" as const : "SIN_PERIODO" as const };
  return { consulta, recargar, emitido: !!clave && (confirmado === clave || consulta.datos?.emitido === true), marcarEmitido: () => setConfirmado(clave) };
}
