import type { Tone } from "@/components/ui/Badge";
import type { BorradorComunicado, NotificacionLog } from "@/lib/api";

export type EstadoEnvio = NotificacionLog["estado"];

export const ESTADOS_ENVIO: Record<EstadoEnvio, { label: string; plural: string; tone: Tone }> = {
  ENTREGADO: { label: "Entregado", plural: "entregados", tone: "success" },
  ENVIADO: { label: "Enviado, entrega sin confirmar", plural: "enviados", tone: "info" },
  EN_COLA: { label: "En cola", plural: "en cola", tone: "info" },
  REINTENTANDO: { label: "Reintentando", plural: "reintentando", tone: "warning" },
  FALLIDO_PERMANENTE: { label: "Fallido", plural: "fallidos", tone: "danger" },
  OMITIDO: { label: "Omitido", plural: "omitidos", tone: "neutral" },
};

export const ORDEN_ESTADOS: EstadoEnvio[] = [
  "ENTREGADO",
  "ENVIADO",
  "EN_COLA",
  "REINTENTANDO",
  "FALLIDO_PERMANENTE",
  "OMITIDO",
];

/** El backend rechaza confirmar una previsualización con más de 15 minutos. */
export const VIGENCIA_PREVISUALIZACION_MS = 15 * 60 * 1000;

export function minutosParaCaducar(creadoEn: string, ahora = Date.now()): number {
  const restante = new Date(creadoEn).getTime() + VIGENCIA_PREVISUALIZACION_MS - ahora;
  return Math.max(0, Math.ceil(restante / 60000));
}

export function horaLimite(creadoEn: string): string {
  return new Date(new Date(creadoEn).getTime() + VIGENCIA_PREVISUALIZACION_MS).toLocaleTimeString("es-PE", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function plural(n: number, singular: string, varios: string): string {
  return `${n} ${n === 1 ? singular : varios}`;
}

/** Avisos de identidad (invitación, cambio de acceso): se reintentan sin cambiar destinatario. */
export function esAvisoIdentidad(aviso: Pick<NotificacionLog, "tipo_evento">): boolean {
  return aviso.tipo_evento === "UsuarioInvitadoEvent" || aviso.tipo_evento === "AccesoUsuarioCambiadoEvent";
}

export function esAceptacionIncierta(aviso: Pick<NotificacionLog, "error_mensaje">): boolean {
  return aviso.error_mensaje?.startsWith("ACEPTACION_INCIERTA") ?? false;
}

export function describirAudiencia(contenido: BorradorComunicado["contenido"]): string {
  if (contenido.edificio_ids?.length) return plural(contenido.edificio_ids.length, "edificio", "edificios");
  if (contenido.departamento_ids?.length)
    return plural(contenido.departamento_ids.length, "departamento", "departamentos");
  if (contenido.usuario_ids?.length) return plural(contenido.usuario_ids.length, "persona elegida", "personas elegidas");
  return "Todo el condominio";
}
