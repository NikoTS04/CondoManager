/** Cliente autenticado: los fallos de red o autorización nunca generan éxitos simulados. */
import type { SessionUser, TipoRelacion } from "./session";

export interface Departamento {
  id: string;
  condominio_id?: string;
  edificio_id?: string;
  edificio_nombre?: string;
  activo?: boolean;
  numero: string;
  piso: number;
  coeficiente: string;
  saldo_a_favor: string;
  estado_financiero: "AL_DIA" | "EN_MORA" | "OBSERVADO";
  deuda_vencida?: string;
}

export interface Edificio {
  id: string;
  condominio_id: string;
  nombre_bloque: string;
  total_pisos: number;
}

export interface DepartamentoRegistrado {
  id: string;
  edificio_id: string;
  numero: string;
  piso: number;
  coeficiente_participacion: string;
  saldo_a_favor: string;
  estado_financiero: "AL_DIA" | "EN_MORA" | "OBSERVADO";
  activo: boolean;
  personas_vinculadas?: string[];
}

export interface FilaImportacion {
  fila: number;
  numero: string;
  piso: number | null;
  edificio: string;
  coeficiente: string;
  total_pisos: number | null;
  estado: "NUEVA" | "CREADA" | "YA_EXISTENTE" | "ERROR";
  errores: string[];
}

export interface ResultadoImportacion {
  total_filas: number;
  nuevas: number;
  creadas: number;
  ya_existentes: number;
  rechazadas: number;
  filas: FilaImportacion[];
}

/** Adaptador para las vistas de cuotas que usan el nombre histórico coeficiente. */
export function departamentoParaPortal(departamento: DepartamentoRegistrado): Departamento {
  return { ...departamento, coeficiente: departamento.coeficiente_participacion };
}

export interface AreaComun {
  id: string;
  condominio_id: string;
  nombre: string;
  descripcion: string | null;
  aforo_maximo: number;
  costo_reserva: string;
  esta_activa: boolean;
  edificio_id: string | null;
  edificio_nombre: string | null;
  hora_apertura: string;
  hora_cierre: string;
  tiempo_maximo_horas: number;
  moneda: Moneda;
  zona_horaria: "America/Lima";
}

export interface BloqueoArea {
  id: string; area_id: string; inicio: string; fin: string; activo: boolean;
}

export function listarBloqueos(cid: string, aid: string): Promise<BloqueoArea[]> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos`, { cache: "no-store" });
}

export function crearBloqueo(cid: string, aid: string, datos: { inicio: string; fin: string; motivo: string }): Promise<BloqueoArea> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos`, { method: "POST", body: JSON.stringify(datos) });
}


export interface SolicitudCierre {
  inicio: string | null;
  fin: string;
  motivo: string;
}

export interface VistaCierre {
  operacion_id: string;
  inicio: string;
  fin: string;
  reservas: {
    id: string; titular: string | null; departamento: string; edificio: string;
    inicio: string; fin: string; en_curso: boolean;
  }[];
}

export interface AvisosCierre {
  reservas_canceladas: number;
  avisos_por_estado: Record<string, number>;
  items: { reserva_id: string; estado: string }[];
}

interface CierreConfirmado extends AvisosCierre {
  bloqueo: BloqueoArea;
  reservas_en_curso: string[];
}

export function previsualizarCierre(cid: string, aid: string, datos: SolicitudCierre): Promise<VistaCierre> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos/previsualizar`, {
    method: "POST", body: JSON.stringify(datos),
  });
}

export function confirmarCierre(
  cid: string, aid: string, datos: SolicitudCierre, vista: VistaCierre
): Promise<CierreConfirmado> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos/confirmar`, {
    method: "POST",
    body: JSON.stringify({
      ...datos, operacion_id: vista.operacion_id, reservas_ids: vista.reservas.map((reserva) => reserva.id),
    }),
  });
}

export function consultarAvisosCierre(cid: string, aid: string, bid: string): Promise<AvisosCierre> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos/${encodeURIComponent(bid)}/avisos`, {
    cache: "no-store",
  });
}

export function levantarBloqueo(cid: string, aid: string, bid: string): Promise<BloqueoArea> {
  return recursoRequest(`${rutaAreas(cid)}/${encodeURIComponent(aid)}/bloqueos/${encodeURIComponent(bid)}`, { method: "DELETE" });
}

export interface ConfigurarAreaPayload {
  nombre: string;
  descripcion: string | null;
  edificio_id: string | null;
  aforo_maximo: number;
  costo_reserva: string;
  hora_apertura: string;
  hora_cierre: string;
  tiempo_maximo_horas: number;
}

function rutaAreas(condominioId: string): string {
  return `/condominios/${encodeURIComponent(condominioId)}/areas`;
}

export function listarCatalogoAreas(condominioId: string, activa?: boolean, limit = 50, offset = 0): Promise<AreaComun[]> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (activa !== undefined) params.set("esta_activa", String(activa));
  return recursoRequest(`${rutaAreas(condominioId)}?${params}`);
}

export function registrarArea(condominioId: string, datos: ConfigurarAreaPayload): Promise<AreaComun> {
  return recursoRequest(rutaAreas(condominioId), { method: "POST", body: JSON.stringify(datos) });
}

export function configurarArea(condominioId: string, areaId: string, datos: ConfigurarAreaPayload): Promise<AreaComun> {
  return recursoRequest(`${rutaAreas(condominioId)}/${encodeURIComponent(areaId)}`, { method: "PUT", body: JSON.stringify(datos) });
}

export function cambiarEstadoArea(condominioId: string, areaId: string, esta_activa: boolean): Promise<AreaComun> {
  return recursoRequest(`${rutaAreas(condominioId)}/${encodeURIComponent(areaId)}/estado`, { method: "PATCH", body: JSON.stringify({ esta_activa }) });
}

export interface Reserva {
  id: string;
  condominio_id: string;
  area_id: string;
  area_nombre?: string | null;
  departamento_id: string;
  fecha_reserva: string;
  hora_inicio: string;
  hora_fin: string;
  costo_reserva: string;
  estado_pago?: "PENDIENTE" | "PAGADO" | "NO_APLICA";
  moneda: Moneda;
  zona_horaria: "America/Lima" | "UTC";
  estado: "CONFIRMADA" | "CANCELADA" | "SOLICITADA" | "RECHAZADA" | "COMPLETADA";
  creado_en: string;
}

export interface ComprobantePago {
  id: string;
  departamento_id: string;
  cargos_incidencia_ids?: string[];
  reserva_ids?: string[];
  origen?: "REPORTE_MANUAL" | "PASARELA_SIMULADA";
  banco: string;
  numero_operacion: string;
  fecha_operacion: string;
  monto: string;
  estado: "EN_REVISION" | "APROBADO" | "RECHAZADO" | "OBSERVADO";
  idempotency_hash: string;
  url_voucher: string;
  motivo_rechazo: string | null;
}

export interface NotificacionLog {
  id: string;
  condominio_id: string;
  departamento_id: string | null;
  usuario_destinatario_id: string | null;
  evento_id: string | null;
  tipo_evento: string;
  canal: "EMAIL" | "WHATSAPP" | "SMS" | "PUSH";
  destinatario: string;
  asunto: string | null;
  cuerpo: string;
  estado: "ENTREGADO" | "ENVIADO" | "REINTENTANDO" | "FALLIDO_PERMANENTE" | "EN_COLA" | "OMITIDO";
  intentos: number;
  ciclo: number;
  transporte: "SIMULADO" | "PROVEEDOR";
  proximo_reintento: string | null;
  error_mensaje: string | null;
  proveedor_message_id: string | null;
  fecha_creacion: string;
  fecha_actualizacion: string;
}

export type Moneda = "PEN" | "USD";
export type ReglaMoraTipo = "MONTO_DIARIO" | "MONTO_FIJO" | "PORCENTAJE_SALDO";

export interface CrearCondominioPayload {
  nombre: string;
  direccion: string;
  moneda: Moneda;
  regla_mora_tipo: ReglaMoraTipo;
  monto_mora_fijo: string | null;
  monto_mora_diario?: string | null;
  tasa_mora_porcentaje: string | null;
  dia_vencimiento: number;
  dias_gracia: number;
}

export interface Condominio extends CrearCondominioPayload {
  politica_version: number;
  id: string;
  activo: boolean;
  creado_en: string;
}

export type EstadoPresupuesto = "BORRADOR" | "APROBADO";

export interface DatosPresupuestoPayload {
  periodo: string;
  moneda: Moneda;
  monto_total: string;
  fecha_vencimiento: string;
  items?: ItemPresupuesto[] | null;
  version_esperada?: number;
}

export interface ConceptoPresupuestal {
  id: string; condominio_id: string; codigo: string; categoria: string; descripcion: string; activo: boolean;
}

export interface ItemPresupuesto {
  id: string; concepto_id: string; monto_periodo: string; tipo_movimiento: "CARGO" | "ABONO";
  seccion: "AACC" | "EDIFICIO" | "CRONOGRAMA_AACC";
  metodo_asignacion: "POR_PISOS" | "DIRECTO_EDIFICIO" | "ASIGNACION_EXPLICITA";
  metodo_unitario?: "EQUITATIVA" | "POR_ALICUOTA";
  edificio_id?: string | null; descripcion?: string; codigo_origen?: string;
  observacion_origen?: string; referencia_servicio?: string; referencia_documento?: string;
  asignaciones_explicitas?: Record<string, string>; motivo_asignacion?: string;
  monto_origen_condominio?: string | null; monto_origen_edificio?: string | null; monto_unitario_origen?: string | null;
  obligacion_referencia?: string; numero_cuota?: number | null; total_cuotas?: number | null;
  monto_total_obligacion?: string | null; monto_cubierto_moras?: string;
}

export function listarConceptosPresupuestales(cid: string): Promise<ConceptoPresupuestal[]> {
  return recursoRequest(`/condominios/${encodeURIComponent(cid)}/conceptos-presupuestales`);
}
export function crearConceptoPresupuestal(cid: string, datos: { codigo: string; categoria: string; descripcion: string }): Promise<ConceptoPresupuestal> {
  return recursoRequest(`/condominios/${encodeURIComponent(cid)}/conceptos-presupuestales`, { method: "POST", body: JSON.stringify(datos) });
}
export interface ReporteProrrateo {
  version: number; estado: string; monto_total: string;
  cuotas?: Record<string, string>;
  edificios: { id: string; nombre: string; pisos: number }[];
  items: { id: string; codigo: string; descripcion: string; seccion: string; monto_periodo: string;
    tipo_movimiento: string; metodo_asignacion: string;
    asignaciones: { edificio_id: string; monto: string; monto_bruto?: string; monto_cubierto_moras?: string; unitario: string; unidades: number }[] }[];
  fondos_moras?: ResumenFondoMoras[];
}

export interface ResumenFondoMoras {
  edificio_id: string; periodo: string; moneda: Moneda; capturado_en: string;
  saldo_disponible: string; saldo_reservado: string; total_aplicado: string;
  saldo_disponible_inicial: string; cobros_netos_periodo: string; reservas_periodo: string;
  cobros_confirmados_periodo: string; reversos_cobro_periodo: string; aplicaciones_confirmadas_periodo: string;
  liberaciones_periodo: string; saldo_disponible_final: string; mora_pendiente_cobro: string;
  movimientos?: { id: string; tipo: string; importe: string; fecha_local: string }[];
}
export interface AplicacionMoras {
  id: string; presupuesto_id: string; item_id: string; edificio_id: string; monto: string;
  motivo: string; estado: "RESERVADA" | "CONFIRMADA" | "LIBERADA"; creado_en: string;
}
export function consultarFondoMoras(eid: string, periodo: string): Promise<ResumenFondoMoras> {
  return recursoRequest(`/edificios/${encodeURIComponent(eid)}/fondos-moras?periodo=${encodeURIComponent(periodo)}`);
}
export function listarAplicacionesMoras(id: string): Promise<AplicacionMoras[]> {
  return recursoRequest(`/presupuestos/${encodeURIComponent(id)}/aplicaciones-moras`);
}
export async function reservarMoras(id: string, clave: string, payload: {
  version_esperada: number; item_id: string; edificio_id: string; monto: string; motivo: string;
}): Promise<AplicacionMoras> {
  const response = await fetchProtegido(`/presupuestos/${encodeURIComponent(id)}/aplicaciones-moras`, {
    method: "POST", headers: { ...getAuthHeaders(), "Idempotency-Key": clave }, body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(obtenerMensajeError(data, "No se pudo reservar el fondo."));
  return data as AplicacionMoras;
}
export async function liberarMoras(id: string, aplicacionId: string, version: number): Promise<void> {
  const response = await fetchProtegido(`/presupuestos/${encodeURIComponent(id)}/aplicaciones-moras/${encodeURIComponent(aplicacionId)}?version_esperada=${version}`, {
    method: "DELETE", headers: getAuthHeaders(),
  });
  if (!response.ok) throw new Error(obtenerMensajeError(await response.json(), "No se pudo liberar la reserva."));
}
export function consultarProrrateo(id: string, edificioId?: string): Promise<ReporteProrrateo> {
  const query = edificioId ? `?${new URLSearchParams({ edificio_id: edificioId })}` : "";
  return recursoRequest(`/presupuestos/${encodeURIComponent(id)}/prorrateo${query}`);
}

export async function exportarProrrateo(id: string, version: number, formato: "pdf" | "docx", edificioId: string): Promise<void> {
  const query = new URLSearchParams({ version: String(version), formato, edificio_id: edificioId });
  if (!edificioId) query.delete("edificio_id");
  const response = await fetchProtegido(`/presupuestos/${encodeURIComponent(id)}/prorrateo/exportar?${query}`, { headers: getAuthHeaders() });
  if (!response.ok) throw new Error(obtenerMensajeError(await response.json(), "No se pudo generar el reporte."));
  const url = URL.createObjectURL(await response.blob());
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = `Prorrateo-${id}-${edificioId}-v${version}.${formato}`;
  document.body.appendChild(enlace); enlace.click(); enlace.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface CrearPresupuestoPayload extends DatosPresupuestoPayload {
  condominio_id: string;
}

export interface PresupuestoMensual extends CrearPresupuestoPayload {
  version: number;
  id: string;
  estado: EstadoPresupuesto;
  creado_por: string;
  creado_en: string;
  aprobado_por: string | null;
  aprobado_en: string | null;
  actualizado_en: string;
}

export interface PresupuestoApiResult {
  ok: boolean;
  data?: PresupuestoMensual;
  error?: string;
  errorCode?: string;
  notFound?: boolean;
}

export type AuthenticatedUser = SessionUser;

export interface LoginResult {
  access_token: string;
  usuario: AuthenticatedUser;
}

export interface CuentaUsuario {
  id: string;
  email: string;
  nombre: string;
  apellido: string;
  telefono: string | null;
  documento_identidad: string;
  esta_activo: boolean;
  creado_en: string;
}

export interface CrearUsuarioPayload {
  email: string;
  password: string;
  nombre: string;
  apellido: string;
  telefono: string | null;
  documento_identidad: string;
}

export type RolContextual = "ADMIN_JUNTA" | "AUDITOR" | "RESIDENTE";

export interface AsignacionRol {
  usuario_id: string;
  condominio_id: string;
  rol: RolContextual | "SUPERADMIN";
  es_activo: boolean;
}

export interface CuentaUsuarioConRol extends CuentaUsuario {
  rol: AsignacionRol["rol"];
  rol_activo: boolean;
  es_superadmin: boolean;
}

export interface VinculoUsuario {
  id: string;
  usuario_id: string;
  condominio_id: string;
  departamento_id: string;
  numero: string;
  edificio_id: string;
  edificio_nombre: string;
  tipo_relacion: TipoRelacion;
  es_activo: boolean;
  departamento_activo: boolean;
}

function rutaVinculos(condominioId: string, usuarioId: string): string {
  return `/condominios/${encodeURIComponent(condominioId)}/usuarios/${encodeURIComponent(usuarioId)}/departamentos`;
}

export interface CondicionesPago {
  departamento_id: string;
  version: number;
  vinculo_responsable_id: string | null;
  dias_gracia_override: number | null;
  dias_gracia_efectivos: number;
}

export function consultarCondicionesPago(departamentoId: string): Promise<CondicionesPago> {
  return recursoRequest(`/departamentos/${encodeURIComponent(departamentoId)}/condiciones-pago`);
}

export function guardarCondicionesPago(departamentoId: string, datos: {
  vinculo_responsable_id: string | null; dias_gracia_override: number | null;
  version_esperada: number; motivo: string;
}): Promise<CondicionesPago> {
  return recursoRequest(`/departamentos/${encodeURIComponent(departamentoId)}/condiciones-pago`, {
    method: "PUT", body: JSON.stringify(datos),
  });
}

export function listarVinculosUsuario(condominioId: string, usuarioId: string): Promise<VinculoUsuario[]> {
  return recursoRequest(rutaVinculos(condominioId, usuarioId));
}

export function asignarVinculoUsuario(condominioId: string, usuarioId: string, departamentoId: string, tipo_relacion: TipoRelacion): Promise<VinculoUsuario> {
  return recursoRequest(`${rutaVinculos(condominioId, usuarioId)}/${encodeURIComponent(departamentoId)}`, {
    method: "PUT", body: JSON.stringify({ tipo_relacion }),
  });
}

export function revocarVinculoUsuario(condominioId: string, usuarioId: string, departamentoId: string): Promise<VinculoUsuario> {
  return recursoRequest(`${rutaVinculos(condominioId, usuarioId)}/${encodeURIComponent(departamentoId)}`, { method: "DELETE" });
}

function rutaRol(condominioId: string, usuarioId: string): string {
  return `/condominios/${encodeURIComponent(condominioId)}/usuarios/${encodeURIComponent(usuarioId)}/rol`;
}

export function consultarRolUsuario(condominioId: string, usuarioId: string): Promise<AsignacionRol> {
  return recursoRequest(rutaRol(condominioId, usuarioId));
}

export function asignarRolUsuario(condominioId: string, usuarioId: string, rol: RolContextual): Promise<AsignacionRol> {
  return recursoRequest(rutaRol(condominioId, usuarioId), { method: "PUT", body: JSON.stringify({ rol }) });
}

export function revocarRolUsuario(condominioId: string, usuarioId: string): Promise<AsignacionRol> {
  return recursoRequest(rutaRol(condominioId, usuarioId), { method: "DELETE" });
}

export function listarUsuarios(condominioId: string, limit = 50, offset = 0): Promise<CuentaUsuarioConRol[]> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/usuarios?limit=${limit}&offset=${offset}`);
}

export type UsoSelector = "SALIENTE_INQUILINO" | "SALIENTE_JUNTA" | "ENTRANTE" | "ASIGNACION";
export interface CandidatoUsuario {
  id: string; nombre: string; apellido: string; email: string;
  unidades: Pick<VinculoUsuario, "departamento_id" | "edificio_nombre" | "numero" | "tipo_relacion">[];
}

export function buscarCandidatos(cid: string, uso: UsoSelector, q: string, limit: number, offset: number): Promise<CandidatoUsuario[]> {
  const params = new URLSearchParams({ uso, q, limit: String(limit), offset: String(offset) });
  return recursoRequest(`/condominios/${encodeURIComponent(cid)}/usuarios/candidatos?${params}`);
}

export function crearUsuario(condominioId: string, datos: CrearUsuarioPayload): Promise<CuentaUsuario> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/usuarios`, {
    method: "POST", body: JSON.stringify(datos),
  });
}

export interface InvitacionUsuario {
  id: string; usuario_id: string; email: string;
  estado: "PENDIENTE" | "UTILIZADA" | "EXPIRADA" | "REVOCADA";
  expira_en: string; creado_en: string; notificacion_id: string; estado_correo: string;
}

export function listarInvitaciones(condominioId: string, offset = 0): Promise<InvitacionUsuario[]> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/invitaciones?limit=50&offset=${offset}`);
}

export function invitarUsuario(condominioId: string, datos: Omit<CrearUsuarioPayload, "password">, clave: string): Promise<InvitacionUsuario> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/invitaciones`, {
    method: "POST", headers: { "Idempotency-Key": clave }, body: JSON.stringify(datos),
  });
}

export function modificarInvitacion(condominioId: string, id: string, reenviar: boolean, clave: string): Promise<InvitacionUsuario> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/invitaciones/${encodeURIComponent(id)}${reenviar ? "/reenviar" : ""}`, {
    method: reenviar ? "POST" : "DELETE", headers: { "Idempotency-Key": clave },
  });
}

export interface RelevoAcceso {
  tipo: "JUNTA" | "INQUILINO"; saliente_id: string; entrante_id: string;
  departamento_id?: string; rol_saliente?: "RESIDENTE" | "AUDITOR" | null;
}

export function relevarAcceso(condominioId: string, datos: RelevoAcceso, clave: string): Promise<{ operacion_id: string; estado: "CONFIRMADO" }> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/relevos`, {
    method: "POST", headers: { "Idempotency-Key": clave }, body: JSON.stringify(datos),
  });
}

export async function activarCuenta(token: string, password: string): Promise<{ estado: "ACTIVADO"; mensaje: string }> {
  // Ruta pública: un error del enlace no revoca una sesión administrativa abierta.
  const response = await fetch(`${API_BASE}/auth/activar`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
  const data = await response.json();
  if (!response.ok) throw new ApiError(obtenerMensajeError(data, "No se pudo activar la cuenta."), response.status, obtenerCodigoError(data));
  return data;
}

export function cambiarEstadoUsuario(condominioId: string, usuarioId: string, esta_activo: boolean): Promise<CuentaUsuario> {
  return recursoRequest(`/usuarios/${encodeURIComponent(usuarioId)}/estado?condominio_id=${encodeURIComponent(condominioId)}`, {
    method: "PATCH", body: JSON.stringify({ esta_activo }),
  });
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

function getAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("condo_token");
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
  }
  return headers;
}

function obtenerMensajeError(data: unknown, fallback: string): string {
  if (!data || typeof data !== "object") return fallback;
  const payload = data as {
    mensaje?: string;
    detail?: { mensaje?: string } | string;
  };
  if (payload.mensaje) return payload.mensaje;
  if (typeof payload.detail === "string") return payload.detail;
  return payload.detail?.mensaje || fallback;
}

function obtenerCodigoError(data: unknown): string | undefined {
  if (!data || typeof data !== "object") return undefined;
  const payload = data as {
    error_code?: string;
    detail?: { error_code?: string };
  };
  return payload.error_code || payload.detail?.error_code;
}

export async function iniciarSesion(email: string, password: string, condominioId?: string): Promise<LoginResult> {
  const response = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, condominio_id: condominioId }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw data;
  }
  return data as LoginResult;
}

export function obtenerSesion(): Promise<AuthenticatedUser> {
  return recursoRequest("/auth/me");
}

async function fetchProtegido(ruta: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`${API_BASE}${ruta}`, init);
  if (response.status === 401 && typeof window !== "undefined" && typeof window.dispatchEvent === "function") {
    window.dispatchEvent(new Event("condomanager:sesion-revocada"));
  }
  return response;
}

async function recursoRequest<T>(ruta: string, init: RequestInit = {}): Promise<T> {
  const headers = getAuthHeaders();
  if (init.body instanceof FormData) delete headers["Content-Type"];
  new Headers(init.headers).forEach((value, key) => { headers[key] = value; });
  const response = await fetchProtegido(ruta, { ...init, headers });
  const data = await response.json();
  if (!response.ok) {
    const payload = data.detail && typeof data.detail === "object" ? data.detail : data;
    throw new ApiError(obtenerMensajeError(data, "No se pudo completar la operación."),
      response.status, obtenerCodigoError(data), payload.detalles);
  }
  return data as T;
}

export type UrgenciaIncidencia = "BAJA" | "MEDIA" | "ALTA" | "URGENTE";
export type AlcanceIncidencia = "EDIFICIO" | "CONDOMINIO";

export interface AlertaIncidencia {
  id: string; categoria: string; categoria_confirmada: string | null;
  ubicacion: string; alcance: AlcanceIncidencia;
  estado: "REGISTRADO" | "ASIGNADO" | "EN_PROCESO" | "RESUELTO";
  creado_en: string;
}

export function listarCategoriasIncidencia(signal?: AbortSignal): Promise<{ items: string[] }> {
  return recursoRequest("/incidencias/categorias", { signal, cache: "no-store" });
}

export function listarAlertasIncidencia(departamentoId: string, offset = 0, signal?: AbortSignal): Promise<{ items: AlertaIncidencia[]; hay_mas: boolean }> {
  const query = new URLSearchParams({ departamento_id: departamentoId, offset: String(offset), limit: "50" });
  return recursoRequest(`/incidencias/alertas?${query}`, { signal, cache: "no-store" });
}

export const NIVELES_INCIDENCIA: Record<UrgenciaIncidencia, string> = {
  BAJA: "Baja", MEDIA: "Media", ALTA: "Alta", URGENTE: "Urgente",
};

interface ReporteIncidencia {
  id: string;
  departamento_id: string;
  ubicacion: string;
  alcance: AlcanceIncidencia;
  categoria: string;
  descripcion: string;
  urgencia: UrgenciaIncidencia;
  creado_en: string;
  tiene_evidencia: boolean;
}

export type EstadoIncidencia =
  | "REGISTRADO" | "RECHAZADO" | "ASIGNADO" | "EN_PROCESO" | "RESUELTO" | "CERRADO";

export interface Incidencia extends ReporteIncidencia {
  estado: EstadoIncidencia;
  categoria_confirmada: string | null;
  prioridad: UrgenciaIncidencia | null;
  motivo_rechazo: string | null;
  version: number;
  asignacion_actual_id: string | null;
  responsable_usuario_id: string | null;
  responsable_proveedor_id: string | null;
  fecha_asignacion: string | null;
  plazo: string | null;
}

export interface RegistroIncidencia extends ReporteIncidencia {
  estado: "REGISTRADO";
  advertencia_evidencia: string | null;
}

export interface BandejaIncidencias {
  items: Incidencia[];
  hay_mas: boolean;
}

export type RevisionIncidencia =
  | { accion: "CLASIFICAR"; version: number; categoria: string; prioridad: UrgenciaIncidencia }
  | { accion: "RECHAZAR"; version: number; motivo: string };

export function registrarIncidencia(datos: FormData, clave: string): Promise<RegistroIncidencia> {
  return recursoRequest("/incidencias", {
    method: "POST",
    headers: { "Idempotency-Key": clave },
    body: datos,
  });
}

export function consultarIncidencia(id: string, signal?: AbortSignal): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}`, { signal });
}

export function listarIncidencias(
  offset: number, limit: number, signal?: AbortSignal,
): Promise<BandejaIncidencias> {
  return recursoRequest(`/incidencias?offset=${offset}&limit=${limit}`, { signal });
}

export function listarMisReportes(
  offset: number, limit: number, signal?: AbortSignal,
): Promise<BandejaIncidencias> {
  return recursoRequest(`/incidencias/mis-reportes?offset=${offset}&limit=${limit}`, { signal });
}

export function revisarIncidencia(id: string, revision: RevisionIncidencia): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/revision`, {
    method: "PATCH",
    body: JSON.stringify(revision),
  });
}

export interface SolicitudAsignacion {
  version: number;
  responsable_usuario_id?: string;
  responsable_proveedor_id?: string;
  proveedor_nombre?: string;
  correo_proveedor?: string;
  plazo: string;
  nota?: string;
}

export interface AsignacionIncidencia {
  asignacion_id: string;
  incidencia_id: string;
  responsable_usuario_id: string | null;
  responsable_proveedor_id: string | null;
  plazo: string;
  nota: string | null;
  estado: "ASIGNADO";
  version: number;
  avisos_encolados: number;
}

export interface AvisoAsignacion {
  asignacion_id: string;
  destinatario_tipo: "RESIDENTE" | "PROVEEDOR";
  estado: "EN_COLA" | "ENVIADO" | "ENTREGADO" | "REINTENTANDO"
    | "FALLIDO_PERMANENTE" | "OMITIDO" | "CONTACTO_FALTANTE";
  aviso_id: string | null;
  intentos: number | null;
  fecha_actualizacion: string | null;
  alerta_abierta: boolean;
}

export function asignarIncidencia(
  id: string, solicitud: FormData, clave: string,
): Promise<AsignacionIncidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/asignacion`, {
    method: "POST",
    headers: { "Idempotency-Key": clave },
    body: solicitud,
  });
}

export function consultarAvisosAsignacion(
  id: string, signal?: AbortSignal,
): Promise<{ items: AvisoAsignacion[]; hay_mas: boolean }> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/avisos`, { signal });
}

export interface ActualizacionIncidencia {
  id: string;
  incidencia_id: string;
  actor_id: string;
  tipo: "COMENTARIO" | "CAMBIO_ESTADO" | "COSTO";
  descripcion: string;
  publico: boolean;
  repuesto: string | null;
  monto: string | null;
  monto_repuesto: string | null;
  monto_mano_obra: string | null;
  estado_anterior: string | null;
  estado_nuevo: string | null;
  tiene_evidencia: boolean;
  creado_en: string;
}

export function registrarSeguimientoIncidencia(
  id: string, datos: FormData,
): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/seguimiento`, {
    method: "POST", body: datos,
  });
}

export function resolverIncidencia(id: string, datos: FormData, clave: string): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/resolucion`, {
    method: "POST", body: datos, headers: { "Idempotency-Key": clave },
  });
}

export interface ResumenCostoIncidencia {
  costo: ActualizacionIncidencia | null;
  repartos: RepartoIncidencia[];
  requiere_regularizacion: boolean;
}

export function consultarCostoIncidencia(id: string, signal?: AbortSignal): Promise<ResumenCostoIncidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/costo-unico`, { signal, cache: "no-store" });
}

export function regularizarCostoIncidencia(id: string, datos: FormData, clave: string): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/costo-unico`, {
    method: "POST", body: datos, headers: { "Idempotency-Key": clave },
  });
}

export function previsualizarResolucionIncidencia(id: string, metodo: ConfiguracionReparto["metodo"]): Promise<RepartoIncidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/resolucion/previsualizacion`, {
    method: "POST", body: JSON.stringify({ metodo }),
  });
}

export function consultarHistorialIncidencia(
  id: string, signal?: AbortSignal, offset = 0,
): Promise<{ items: ActualizacionIncidencia[]; hay_mas: boolean }> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/historial?offset=${offset}`, { signal });
}

export function confirmarIncidencia(
  id: string, version: number, calificacion: number, comentario?: string,
): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/confirmacion`, {
    method: "POST",
    body: JSON.stringify({ version, calificacion, ...(comentario ? { comentario } : {}) }),
  });
}

export function reabrirIncidencia(
  id: string, version: number, motivo: string,
): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/reapertura`, {
    method: "POST",
    body: JSON.stringify({ version, motivo }),
  });
}

export function cerrarAdministrativamenteIncidencia(
  id: string, version: number, motivo: string,
): Promise<Incidencia> {
  return recursoRequest(`/incidencias/${encodeURIComponent(id)}/cierre-administrativo`, {
    method: "POST",
    body: JSON.stringify({ version, motivo }),
  });
}

export async function descargarEvidenciaActualizacion(
  incidenciaId: string, actualizacionId: string,
): Promise<void> {
  const respuesta = await fetchProtegido(
    `/incidencias/${encodeURIComponent(incidenciaId)}/actualizaciones/${encodeURIComponent(actualizacionId)}/evidencia`,
    { headers: getAuthHeaders() },
  );
  if (!respuesta.ok) throw new Error("No pudimos descargar la evidencia.");
  const datos = await respuesta.blob();
  const enlace = document.createElement("a");
  enlace.href = URL.createObjectURL(datos);
  enlace.download = `evidencia-${actualizacionId}`;
  enlace.click();
  enlace.remove();
}

export async function descargarFotoIncidencia(id: string): Promise<void> {
  const response = await fetchProtegido(`/incidencias/${encodeURIComponent(id)}/evidencia`, {
    headers: getAuthHeaders(),
  });
  if (!response.ok) throw new Error("No pudimos descargar la foto. Inténtalo de nuevo.");
  const foto = await response.blob();
  const url = URL.createObjectURL(foto);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = `incidencia-${id}.${foto.type === "image/png" ? "png" : "jpg"}`;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export class ApiError extends Error {
  constructor(message: string, public status: number, public errorCode?: string,
    public detalles?: Record<string, unknown>) {
    super(message);
  }
}


export type EstadoEgreso = "BORRADOR" | "PENDIENTE_APROBACION" | "APROBADO" | "RECHAZADO" | "PAGO_PARCIAL" | "PAGADO" | "CANCELADO";

export interface EgresoAdministrativo {
  id: string;
  concepto_id: string;
  proveedor_id: string | null;
  proveedor: { razon_social: string } | null;
  concepto_codigo: string;
  descripcion: string;
  justificacion: string;
  moneda: "PEN" | "USD";
  fecha_gasto: string;
  monto_pactado: string | null;
  monto_solicitado: string;
  monto_aprobado: string | null;
  monto_pagado: string;
  estado: EstadoEgreso;
  version: number;
  creado_por: string;
  documentos: { id: string; tipo: string; archivo_nombre: string }[];
  aprobaciones: { id: string; actor_id: string; decision: string; motivo: string | null; vigente: boolean }[];
  pagos: { id: string; cuenta_id: string; referencia: string; monto: string; fecha_pago: string; estado: string }[];
  historial: {
    id: string; accion: string; motivo: string;
    estado_anterior_snapshot: { saldo_caja?: string };
    estado_posterior_snapshot: { saldo_caja?: string; pago_id?: string };
  }[];
}

export interface PoliticaEgresos {
  umbral: string | null;
  pagos_parciales_habilitados: boolean;
  version: number;
  configurada: boolean;
}

export interface CuentaOperativa {
  id: string;
  cuenta_referencia: string;
  moneda: "PEN" | "USD";
  saldo: string;
  activa: boolean;
}

export interface ResumenCaja {
  cuentas: CuentaOperativa[];
  movimientos: { id: string; cuenta_id: string; tipo: string; importe: string; fecha_operacion: string }[];
}

const rutaFinanzasJunta = (cid: string) => `/condominios/${encodeURIComponent(cid)}`;

export function listarEgresos(cid: string, offset: number, signal?: AbortSignal) {
  return recursoRequest<{ items: EgresoAdministrativo[]; hay_mas: boolean }>(
    `${rutaFinanzasJunta(cid)}/egresos?offset=${offset}`, { cache: "no-store", signal },
  );
}

export function consultarPoliticaEgresos(cid: string, signal?: AbortSignal) {
  return recursoRequest<PoliticaEgresos>(
    `${rutaFinanzasJunta(cid)}/egresos/configuracion-aprobacion`, { cache: "no-store", signal },
  );
}

export function consultarEgreso(cid: string, id: string, signal?: AbortSignal) {
  return recursoRequest<EgresoAdministrativo>(
    `${rutaFinanzasJunta(cid)}/egresos/${encodeURIComponent(id)}`, { cache: "no-store", signal },
  );
}

export function consultarCajaOperativa(cid: string, signal?: AbortSignal) {
  return recursoRequest<ResumenCaja>(`${rutaFinanzasJunta(cid)}/caja`, { cache: "no-store", signal });
}

export function mutarEgreso<T>(
  cid: string, ruta: string, datos: object, method: "POST" | "PATCH" | "PUT" = "POST", clave?: string,
) {
  return recursoRequest<T>(`${rutaFinanzasJunta(cid)}${ruta}`, {
    method, body: JSON.stringify(datos), headers: clave ? { "Idempotency-Key": clave } : undefined,
  });
}

export function adjuntarSustentoEgreso(
  cid: string, archivo: File, destino?: { id: string; tipo: "SUSTENTO" | "EVIDENCIA_PAGO" },
) {
  const datos = new FormData();
  datos.set("archivo", archivo);
  if (destino) datos.set("tipo", destino.tipo);
  const ruta = destino ? `/egresos/${destino.id}/documentos` : "/caja/documentos";
  return recursoRequest<{ id: string }>(`${rutaFinanzasJunta(cid)}${ruta}`, { method: "POST", body: datos });
}

export function abrirSustentoEgreso(cid: string, egresoId: string, documentoId: string) {
  return fetchProtegido(
    `${rutaFinanzasJunta(cid)}/egresos/${egresoId}/documentos/${documentoId}`,
    { headers: getAuthHeaders(), cache: "no-store" },
  );
}

export type AccionExcepcion = "REENVIAR_CORREO" | "CERRAR_CON_MOTIVO" | "REINTENTAR_JOB" | "SOLICITAR_INFORMACION";
type EstadoExcepcion = "ABIERTA" | "EN_PROCESO" | "PENDIENTE_INFORMACION" | "RESUELTA" | "FALLIDA";

export interface Excepcion {
  id: string;
  origen: "CORREO" | "JOB";
  operacion_id: string;
  causa: string;
  prioridad: "ALTA" | "MEDIA";
  estado: EstadoExcepcion;
  creada_en: string;
}

interface ResolucionExcepcion {
  id: string;
  accion: AccionExcepcion;
  motivo: string;
  actor_id: string;
  fecha: string;
  estado: EstadoExcepcion;
  efecto: {
    operacion_id?: string;
    estado_operacion?: string;
    ciclo?: number;
    intento_id?: string | null;
    responsable?: string | null;
    estado_proceso?: string;
  };
}

export interface DetalleExcepcion extends Excepcion {
  evidencia: {
    tipo_evento: string;
    ciclo_fallido: number;
    ciclo_actual: number;
    estado_operacion: string;
    referencia_correlacion: string | null;
    intento_id: string | null;
  };
  historial: ResolucionExcepcion[];
  acciones_permitidas: AccionExcepcion[];
  requiere_revision_correo: boolean;
}

export interface PaginaExcepciones {
  items: Excepcion[];
  hay_mas: boolean;
}

export interface SolicitudResolucionExcepcion {
  accion: AccionExcepcion;
  motivo: string;
  nuevo_destinatario?: string;
  responsable?: string;
}

export function listarExcepciones(offset: number, limit: number, signal?: AbortSignal): Promise<PaginaExcepciones> {
  return recursoRequest(`/excepciones?offset=${offset}&limit=${limit}`, { signal });
}

export function consultarExcepcion(id: string, signal?: AbortSignal): Promise<DetalleExcepcion> {
  return recursoRequest(`/excepciones/${encodeURIComponent(id)}`, { signal });
}

export function resolverExcepcion(
  id: string, solicitud: SolicitudResolucionExcepcion, clave: string,
): Promise<ResolucionExcepcion> {
  return recursoRequest(`/excepciones/${encodeURIComponent(id)}/resoluciones`, {
    method: "POST", headers: { "Idempotency-Key": clave }, body: JSON.stringify(solicitud),
  });
}

function contextoQuery(condominioId?: string | null): string {
  return condominioId ? `?condominio_id=${encodeURIComponent(condominioId)}` : "";
}

async function estructuraRequest<T>(condominioId: string, ruta: string, init: RequestInit = {}): Promise<T> {
  const headers = getAuthHeaders();
  if (init.body instanceof FormData) delete headers["Content-Type"];
  let response: Response;
  try {
    response = await fetchProtegido(`/condominios/${encodeURIComponent(condominioId)}${ruta}`, {
      ...init, headers,
    });
  } catch {
    throw new Error("No se pudo conectar con la API. Comprueba la conexión e inténtalo de nuevo.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(obtenerMensajeError(data, "No se pudo completar la operación de estructura."));
  return data as T;
}

export function listarEdificios(condominioId: string): Promise<Edificio[]> {
  return estructuraRequest(condominioId, "/edificios");
}

export function registrarEdificio(condominioId: string, nombre_bloque: string, total_pisos: number): Promise<Edificio> {
  return estructuraRequest(condominioId, "/edificios", {
    method: "POST", body: JSON.stringify({ nombre_bloque, total_pisos }),
  });
}

export function listarDepartamentos(condominioId: string): Promise<DepartamentoRegistrado[]> {
  return estructuraRequest(condominioId, "/departamentos");
}

export function registrarDepartamento(condominioId: string, edificioId: string, datos: {
  numero: string; piso: number; coeficiente_participacion: string;
}): Promise<DepartamentoRegistrado> {
  return estructuraRequest(condominioId, `/edificios/${encodeURIComponent(edificioId)}/departamentos`, {
    method: "POST", body: JSON.stringify(datos),
  });
}

export function cambiarEstadoDepartamento(condominioId: string, departamentoId: string, activo: boolean): Promise<DepartamentoRegistrado> {
  return estructuraRequest(condominioId, `/departamentos/${encodeURIComponent(departamentoId)}/estado`, {
    method: "PATCH", body: JSON.stringify({ activo }),
  });
}

export function importarEstructura(condominioId: string, archivo: File, confirmar = false): Promise<ResultadoImportacion> {
  const body = new FormData();
  body.append("archivo", archivo);
  return estructuraRequest(condominioId, `/importaciones/${confirmar ? "confirmar" : "previsualizar"}`, {
    method: "POST", body,
  });
}

export async function crearCondominio(
  payload: CrearCondominioPayload
): Promise<{ ok: boolean; data?: Condominio; error?: string }> {
  try {
    const response = await fetchProtegido(`/condominios`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo guardar el condominio."),
      };
    }
    return { ok: true, data: data as Condominio };
  } catch {
    return {
      ok: false,
      error: "No se pudo conectar con la API. La configuración no fue guardada.",
    };
  }
}

export async function listarCondominios(): Promise<{
  ok: boolean;
  data?: Condominio[];
  error?: string;
}> {
  try {
    const response = await fetchProtegido(`/condominios`, {
      headers: getAuthHeaders(),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudieron consultar los condominios."),
      };
    }
    return { ok: true, data: data as Condominio[] };
  } catch {
    return { ok: false, error: "No se pudo conectar con la API." };
  }
}

export async function actualizarPoliticaMora(condominio: Condominio, datos: CrearCondominioPayload, motivo: string): Promise<{ ok: boolean; data?: Condominio; error?: string }> {
  try {
    const { nombre: _nombre, direccion: _direccion, moneda: _moneda, ...politica } = datos;
    const response = await fetchProtegido(`/condominios/${encodeURIComponent(condominio.id)}/politica-mora`, {
      method: "PUT", headers: getAuthHeaders(),
      body: JSON.stringify({ ...politica, version_esperada: condominio.politica_version, motivo }),
    });
    const data = await response.json();
    return response.ok ? { ok: true, data } : { ok: false, error: obtenerMensajeError(data, "No se pudo actualizar la política. Recargue si cambió la versión.") };
  } catch {
    return { ok: false, error: "No se pudo conectar con la API. Recargue antes de reintentar." };
  }
}

export async function obtenerCondominio(
  condominioId: string
): Promise<{ ok: boolean; data?: Condominio; error?: string }> {
  try {
    const response = await fetchProtegido(`/condominios/${condominioId}`, {
      headers: getAuthHeaders(),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo consultar el condominio."),
      };
    }
    return { ok: true, data: data as Condominio };
  } catch {
    return { ok: false, error: "No se pudo conectar con la API." };
  }
}

export async function crearPresupuesto(
  payload: CrearPresupuestoPayload
): Promise<PresupuestoApiResult> {
  try {
    const response = await fetchProtegido(`/presupuestos`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo guardar el presupuesto."),
        errorCode: obtenerCodigoError(data),
      };
    }
    return { ok: true, data: data as PresupuestoMensual };
  } catch {
    return {
      ok: false,
      error: "No se pudo conectar con la API. El presupuesto no fue guardado.",
    };
  }
}

export async function actualizarPresupuesto(
  presupuestoId: string,
  payload: DatosPresupuestoPayload
): Promise<PresupuestoApiResult> {
  try {
    const response = await fetchProtegido(`/presupuestos/${presupuestoId}`, {
      method: "PUT",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo actualizar el presupuesto."),
        errorCode: obtenerCodigoError(data),
      };
    }
    return { ok: true, data: data as PresupuestoMensual };
  } catch {
    return {
      ok: false,
      error: "No se pudo conectar con la API. El presupuesto no fue actualizado.",
    };
  }
}

export async function aprobarPresupuesto(
  presupuestoId: string, version?: number
): Promise<PresupuestoApiResult> {
  try {
    const response = await fetchProtegido(`/presupuestos/${presupuestoId}/aprobar${version === undefined ? "" : `?version_esperada=${version}`}`, {
      method: "POST",
      headers: getAuthHeaders(),
    });
    const data = await response.json();
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo aprobar el presupuesto."),
        errorCode: obtenerCodigoError(data),
      };
    }
    return { ok: true, data: data as PresupuestoMensual };
  } catch {
    return {
      ok: false,
      error: "No se pudo conectar con la API. El presupuesto no fue aprobado.",
    };
  }
}

export async function obtenerPresupuestoPorPeriodo(
  condominioId: string,
  periodo: string
): Promise<PresupuestoApiResult> {
  try {
    const response = await fetchProtegido(
      `/condominios/${condominioId}/presupuestos/${encodeURIComponent(periodo)}`,
      { headers: getAuthHeaders() }
    );
    const data = await response.json();
    const errorCode = obtenerCodigoError(data);
    if (response.status === 404 && errorCode === "PRESUPUESTO_NO_ENCONTRADO") {
      return { ok: true, notFound: true };
    }
    if (!response.ok) {
      return {
        ok: false,
        error: obtenerMensajeError(data, "No se pudo consultar el presupuesto."),
        errorCode,
      };
    }
    return { ok: true, data: data as PresupuestoMensual };
  } catch {
    return { ok: false, error: "No se pudo conectar con la API." };
  }
}

export function fetchDepartamentos(condominioId?: string | null): Promise<Departamento[]> {
  return recursoRequest(`/cuotas/departamentos${contextoQuery(condominioId)}`);
}

export function fetchAreasComunes(condominioId?: string | null): Promise<AreaComun[]> {
  return recursoRequest(`/areas${contextoQuery(condominioId)}`);
}

export interface HorarioOcupado { hora_inicio: string; hora_fin: string }

export interface ReservaAgendaItem {
  area_id: string;
  area_nombre: string;
  fecha_reserva: string;
  hora_inicio: string;
  hora_fin: string;
  tipo: "RESERVA" | "BLOQUEO";
  es_propia: boolean;
}

export function fetchDisponibilidad(areaId: string, fecha: string): Promise<HorarioOcupado[]> {
  return recursoRequest(`/areas/${encodeURIComponent(areaId)}/disponibilidad?fecha=${encodeURIComponent(fecha)}`, { cache: "no-store" });
}

export function fetchAgendaReservas(params?: {
  areaId?: string;
  fechaDesde?: string;
  fechaHasta?: string;
  condominioId?: string | null;
}): Promise<ReservaAgendaItem[]> {
  const query = new URLSearchParams();
  if (params?.areaId) query.set("area_id", params.areaId);
  if (params?.fechaDesde) query.set("fecha_desde", params.fechaDesde);
  if (params?.fechaHasta) query.set("fecha_hasta", params.fechaHasta);
  if (params?.condominioId) query.set("condominio_id", params.condominioId);
  const sufijo = query.toString() ? `?${query}` : "";
  return recursoRequest(`/reservas/agenda${sufijo}`, { cache: "no-store" });
}

export function fetchReservas(areaId?: string, fecha?: string, condominioId?: string | null): Promise<Reserva[]> {
  const params = new URLSearchParams();
  if (areaId) params.set("area_id", areaId);
  if (fecha) params.set("fecha", fecha);
  if (condominioId) params.set("condominio_id", condominioId);
  return recursoRequest(`/reservas?${params}`);
}

export async function crearReserva(payload: {
  condominio_id: string;
  area_id: string;
  departamento_id: string;
  fecha_reserva: string;
  hora_inicio: string;
  hora_fin: string;
}): Promise<{ ok: boolean; data?: Reserva; error?: string; errorCode?: string }> {
  try {
    const data = await recursoRequest<Reserva>("/reservas", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return { ok: true, data };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "No se pudo crear la reserva.",
      errorCode: error instanceof ApiError ? error.errorCode : undefined };
  }
}

export interface ReservaCancelada {
  id: string;
  estado: "CANCELADA";
  mensaje: string;
  fecha_cancelacion: string;
  ajuste_economico: {
    estado: "NO_APLICA" | "PENDIENTE" | "APLICADO";
    monto: string;
    referencia: string | null;
  };
}

export async function cancelarReserva(
  reservaId: string,
  motivo = "Cancelación voluntaria",
): Promise<{ ok: boolean; data?: ReservaCancelada; error?: string }> {
  try {
    const data = await recursoRequest<ReservaCancelada>(`/reservas/${encodeURIComponent(reservaId)}/cancelar`, {
      method: "POST",
      body: JSON.stringify({ motivo }),
    });
    return { ok: true, data };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "No se pudo cancelar." };
  }
}

export interface DatosReportePago {
  departamento_id: string;
  banco: string;
  numero_operacion: string;
  fecha_operacion: string;
  monto: string;
  cargos_incidencia_ids?: string[];
  reserva_ids?: string[];
}

export interface ResultadoReportePago {
  ok: boolean; error?: string; errorCode?: string; duplicado?: boolean; incierto?: boolean;
  comprobanteId?: string; numeroOperacion?: string; estado?: ComprobantePago["estado"];
}

export async function reportarPago(payload: DatosReportePago & { archivo_voucher: File }): Promise<ResultadoReportePago> {
  try {
    const form = new FormData();
    for (const [campo, valor] of Object.entries(payload)) {
      if (Array.isArray(valor)) valor.forEach((id) => form.append(campo, id));
      else form.append(campo, valor);
    }
    const headers = getAuthHeaders();
    delete headers["Content-Type"];
    const response = await fetchProtegido("/pagos/reportar", {
      method: "POST",
      headers,
      body: form,
    });
    const data = await response.json();
    const errorCode = obtenerCodigoError(data);
    if (!response.ok) return { ok: false, error: obtenerMensajeError(data, "No se pudo reportar el pago."), errorCode, incierto: response.status >= 500 };
    return { ok: true, duplicado: data.codigo === "VOUCHER_EN_EVALUACION", comprobanteId: data.comprobante_id, numeroOperacion: data.numero_operacion, estado: data.estado };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "No se pudo reportar el pago.", incierto: true };
  }
}

export interface CanalPago {
  codigo: string; nombre: string; longitudes: number[]; patron: string; ayuda: string;
}

export interface CoberturaPago {
  tipo: "CUOTAS" | "INCIDENCIAS" | "RESERVAS";
  obligacion_id: string; comprobante_id: string;
  estado: "EN_REVISION" | "OBSERVADO"; conflicto: boolean;
}

export function listarCanalesPago(signal?: AbortSignal): Promise<CanalPago[]> {
  return recursoRequest("/pagos/canales", { signal, cache: "no-store" });
}

export function consultarCoberturasPago(departamentoId: string, signal?: AbortSignal): Promise<{ departamento_id: string; coberturas: CoberturaPago[] }> {
  return recursoRequest(`/pagos/coberturas?${new URLSearchParams({ departamento_id: departamentoId })}`, { signal, cache: "no-store" });
}

export async function pagarEnLinea(payload: Omit<DatosReportePago, "numero_operacion">, clave: string): Promise<ResultadoReportePago> {
  try {
    const response = await fetchProtegido("/pagos/en-linea", {
      method: "POST", headers: { ...getAuthHeaders(), "Idempotency-Key": clave }, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) return { ok: false, error: obtenerMensajeError(data, "No se pudo registrar el pago."), errorCode: obtenerCodigoError(data), incierto: response.status >= 500 };
    return { ok: true, duplicado: ["VOUCHER_EN_EVALUACION", "PAGO_YA_REGISTRADO"].includes(data.codigo), comprobanteId: data.comprobante_id, numeroOperacion: data.numero_operacion, estado: data.estado };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "No se pudo registrar el pago.", incierto: true };
  }
}

export async function reportarPagoSimulado(payload: DatosReportePago): Promise<{ ok: boolean; error?: string; errorCode?: string; duplicado?: boolean }> {
  try {
    const response = await fetchProtegido("/pagos/pasarela-simulada", {
      method: "POST", headers: getAuthHeaders(), body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) return { ok: false, error: obtenerMensajeError(data, "No se pudo registrar la simulación."), errorCode: obtenerCodigoError(data) };
    return { ok: true, duplicado: data.codigo === "VOUCHER_EN_EVALUACION" };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "No se pudo registrar la simulación." };
  }
}

export interface ReservaPendientePago {
  reserva_id: string; concepto: string; fecha_reserva: string;
  hora_inicio: string; hora_fin: string; moneda: "PEN" | "USD"; pendiente: string;
}

export function listarReservasPendientes(departamentoId: string, signal?: AbortSignal): Promise<ReservaPendientePago[]> {
  return recursoRequest(`/pagos/reservas-pendientes?${new URLSearchParams({ departamento_id: departamentoId })}`, { signal, cache: "no-store" });
}

export interface ConfiguracionReparto {
  alcance: "TODOS" | "SELECCIONADOS";
  metodo: "EQUITATIVA" | "POR_ALICUOTA";
  departamento_ids: string[];
  concepto: string;
  motivo: string;
}

export interface RepartoIncidencia {
  id: string | null;
  incidencia_id: string;
  actualizacion_id: string;
  concepto: string;
  motivo: string;
  alcance: ConfiguracionReparto["alcance"];
  metodo: ConfiguracionReparto["metodo"];
  monto: string;
  moneda: "PEN" | "USD";
  huella: string;
  participantes: {
    departamento_id: string; numero: string; edificio: string; coeficiente: string; monto: string;
  }[];
}

export interface CargoIncidencia {
  id: string;
  incidencia_id: string;
  actualizacion_id: string;
  concepto: string;
  moneda: "PEN" | "USD";
  monto: string;
  pagado: string;
  pendiente: string;
  estado: "PENDIENTE" | "PAGADO";
}

export interface CuotaPendiente {
  cuota_id: string; periodo: string; concepto: string; fecha_emision: string;
  fecha_vencimiento: string; estado: string; monto_total_exigible: string;
  monto_pagado: string; monto_pendiente: string; monto_pagable: string;
}

export interface CuotasPendientes {
  departamento_id: string; condominio_id: string; moneda: "PEN" | "USD";
  total_pendiente: string; total_pagable: string; cuotas: CuotaPendiente[];
}

export function listarCuotasPendientes(departamentoId: string, signal?: AbortSignal): Promise<CuotasPendientes> {
  return recursoRequest(`/pagos/cuotas-pendientes?${new URLSearchParams({ departamento_id: departamentoId })}`, { signal, cache: "no-store" });
}

function rutaReparto(iid: string, aid: string) {
  return `/incidencias/${encodeURIComponent(iid)}/costos/${encodeURIComponent(aid)}/reparto`;
}

export function consultarReparto(iid: string, aid: string): Promise<RepartoIncidencia> {
  return recursoRequest(rutaReparto(iid, aid));
}

export function previsualizarReparto(iid: string, aid: string, datos: ConfiguracionReparto): Promise<RepartoIncidencia> {
  return recursoRequest(`${rutaReparto(iid, aid)}/previsualizacion`, {
    method: "POST", body: JSON.stringify(datos),
  });
}

export function publicarReparto(iid: string, aid: string, datos: ConfiguracionReparto, huella: string, clave: string): Promise<RepartoIncidencia> {
  return recursoRequest(rutaReparto(iid, aid), {
    method: "POST", body: JSON.stringify({ ...datos, huella }),
    headers: { "Idempotency-Key": clave },
  });
}

export function listarCargosIncidencias(departamentoId: string, signal?: AbortSignal): Promise<CargoIncidencia[]> {
  return recursoRequest(`/pagos/cargos-incidencias?departamento_id=${encodeURIComponent(departamentoId)}`, { signal, cache: "no-store" });
}

export async function subsanarVoucher(comprobanteId: string, archivo: File): Promise<void> {
  const form = new FormData();
  form.append("archivo_voucher", archivo);
  const headers = getAuthHeaders();
  delete headers["Content-Type"];
  const response = await fetchProtegido(`/pagos/${encodeURIComponent(comprobanteId)}/voucher`, { method: "PUT", headers, body: form });
  const data = await response.json();
  if (!response.ok) throw new Error(obtenerMensajeError(data, "No se pudo subir el voucher."));
}

export interface EvidenciaVoucher {
  evidencia_id: string;
  content_type: string;
  creado_en: string;
}

export async function listarEvidencias(comprobanteId: string, signal?: AbortSignal): Promise<EvidenciaVoucher[]> {
  const response = await fetchProtegido(`/pagos/${encodeURIComponent(comprobanteId)}/evidencias`, {
    headers: getAuthHeaders(), signal,
  });
  if (!response.ok) throw new Error("No se pudo consultar el historial de evidencia.");
  return response.json();
}

export async function visualizarVoucher(comprobanteId: string, evidenciaId: string, signal?: AbortSignal): Promise<Blob> {
  const query = new URLSearchParams({ disposicion: "inline" });
  if (evidenciaId) query.set("evidencia_id", evidenciaId);
  const response = await fetchProtegido(`/pagos/${encodeURIComponent(comprobanteId)}/voucher?${query}`, {
    headers: getAuthHeaders(), signal,
  });
  if (!response.ok) throw new Error("No se pudo visualizar la evidencia. Verifique su sesión y permisos.");
  const blob = await response.blob();
  if (!["image/png", "image/jpeg", "application/pdf"].includes(blob.type)) throw new Error("Formato de evidencia no admitido.");
  return blob;
}

export async function descargarVoucher(comprobante: ComprobantePago): Promise<void> {
  const response = await fetchProtegido(`/pagos/${encodeURIComponent(comprobante.id)}/voucher`, {
    headers: getAuthHeaders(),
  });
  if (!response.ok) {
    const data = await response.json();
    throw new Error(obtenerMensajeError(data, "No se pudo recuperar el voucher."));
  }
  const url = URL.createObjectURL(await response.blob());
  const enlace = document.createElement("a");
  enlace.href = url;
  const extension = { "image/png": "png", "image/jpeg": "jpg", "application/pdf": "pdf" }[response.headers.get("Content-Type") || ""];
  enlace.download = `voucher-${comprobante.id}${extension ? `.${extension}` : ""}`;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  // URL exclusiva de descarga; nunca se envía al servidor ni se persiste.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface Solvencia {
  departamento_id: string;
  saldo_vencido: string;
  habilitado_reservas: boolean;
}

export function fetchSolvencia(departamentoId: string): Promise<Solvencia> {
  return recursoRequest(`/pagos/solvencia/${encodeURIComponent(departamentoId)}`);
}

export interface MovimientoCuenta {
  id: string;
  fecha: string;
  registrado_en: string;
  fecha_operacion: string | null;
  tipo: "EMISION_CUOTA" | "DEVENGO_MORA" | "AJUSTE_MORA" | "PAGO_APROBADO" | "APLICACION_CREDITO" | "DISTRIBUCION_PAGO" | "CARGO_INCIDENCIA";
  descripcion: string;
  importe: string;
  cargo: string;
  abono: string;
  saldo: string;
  cuota_id: string | null;
  comprobante_id: string | null;
  origen_id: string;
  periodo_cuota: string | null;
}

export interface EstadoCuenta {
  departamento_id: string;
  condominio_id: string;
  moneda: Moneda;
  desde: string;
  hasta: string;
  generado_en: string;
  historial_desde: string | null;
  base_historica_sin_fecha: boolean;
  credito_inicial_sin_desglose: string;
  abonos_historicos_sin_desglose: string;
  saldo_base_historico: string;
  saldo_inicial: string;
  cargos_periodo: string;
  abonos_periodo: string;
  saldo_final: string;
  deuda_actual: string;
  deuda_vencida_actual: string;
  saldo_a_favor_actual: string;
  saldo_neto_actual: string;
  total_movimientos: number;
  limite: number;
  offset: number;
  movimientos: MovimientoCuenta[];
  pagos_en_revision: { id: string; fecha_reporte: string; fecha_operacion: string; banco: string; numero_operacion: string; monto: string }[];
}

export function fetchEstadoCuenta(departamentoId: string, desde: string, hasta: string, offset = 0, signal?: AbortSignal): Promise<EstadoCuenta> {
  const query = new URLSearchParams({ desde, hasta, offset: String(offset), limite: "50" });
  return recursoRequest(`/cuotas/departamentos/${encodeURIComponent(departamentoId)}/estado-cuenta?${query}`, { signal, cache: "no-store" });
}

export interface FiltrosComprobantes {
  departamentoId?: string;
  banco?: string;
  estado?: string;
  fechaDesde?: string;
  fechaHasta?: string;
  limit?: number;
  offset?: number;
}

export function fetchComprobantes(
  condominioId?: string | null,
  filtros?: FiltrosComprobantes,
  signal?: AbortSignal,
): Promise<ComprobantePago[]> {
  const params = new URLSearchParams();
  if (condominioId) params.append("condominio_id", condominioId);
  if (filtros?.departamentoId && filtros.departamentoId !== "TODOS") params.append("departamento_id", filtros.departamentoId);
  if (filtros?.banco && filtros.banco.trim()) params.append("banco", filtros.banco.trim());
  if (filtros?.estado && filtros.estado !== "TODOS") params.append("estado", filtros.estado);
  if (filtros?.fechaDesde) params.append("fecha_desde", filtros.fechaDesde);
  if (filtros?.fechaHasta) params.append("fecha_hasta", filtros.fechaHasta);
  if (filtros?.limit) params.append("limit", String(filtros.limit));
  if (filtros?.offset) params.append("offset", String(filtros.offset));

  const qs = params.toString();
  return recursoRequest(`/pagos/comprobantes${qs ? `?${qs}` : ""}`, { signal, cache: "no-store" });
}

export type DecisionPago = "APROBADO" | "RECHAZADO" | "OBSERVADO";

/** Recibo histórico. No representa necesariamente los saldos actuales de CON-14. */
export interface ResultadoRevisionPago {
  comprobante_id: string;
  estado_final: DecisionPago;
  monto_imputado: string;
  nuevo_saldo_departamento: string;
  saldo_a_favor_generado: string;
  departamento_habilitado_reservas: boolean;
  motivo_rechazo: string | null;
}

function validarResultadoPago(data: ResultadoRevisionPago, id: string): ResultadoRevisionPago {
  if (!data || data.comprobante_id !== id ||
      !["APROBADO", "OBSERVADO", "RECHAZADO"].includes(data.estado_final) ||
      ![data.monto_imputado, data.nuevo_saldo_departamento, data.saldo_a_favor_generado]
        .every((v) => typeof v === "string" && /^\d+\.\d{2}$/.test(v)) ||
      typeof data.departamento_habilitado_reservas !== "boolean" ||
      (data.motivo_rechazo !== null && typeof data.motivo_rechazo !== "string")) {
    throw new Error("No se pudo verificar el recibo. Consulta el resultado antes de volver a decidir.");
  }
  return data;
}

export async function fetchResultadoPago(comprobanteId: string, signal?: AbortSignal): Promise<ResultadoRevisionPago> {
  const data = await recursoRequest<ResultadoRevisionPago>(`/pagos/${encodeURIComponent(comprobanteId)}/resultado`, {
    signal, cache: "no-store",
  });
  return validarResultadoPago(data, comprobanteId);
}

export type RespuestaRevisionPago =
  | { ok: true; data: ResultadoRevisionPago }
  | { ok: false; error: string; errorCode?: string; status?: number; incierto: boolean };

export async function conciliarComprobante(
  comprobanteId: string,
  decision: DecisionPago,
  motivo_rechazo?: string,
  notas_internas?: string,
): Promise<RespuestaRevisionPago> {
  try {
    const data = await recursoRequest<ResultadoRevisionPago>(`/pagos/${encodeURIComponent(comprobanteId)}/conciliar`, {
      method: "POST",
      body: JSON.stringify({ decision, motivo_rechazo, notas_internas }),
    });
    const resultado = validarResultadoPago(data, comprobanteId);
    if (resultado.estado_final !== decision) throw new Error("La respuesta no corresponde a la decisión solicitada. Consulta el resultado.");
    return { ok: true, data: resultado };
  } catch (error) {
    return {
      ok: false, error: error instanceof Error ? error.message : "No se pudo conciliar.",
      errorCode: error instanceof ApiError ? error.errorCode : undefined,
      status: error instanceof ApiError ? error.status : undefined,
      incierto: !(error instanceof ApiError) || error.status >= 500 || error.status === 408,
    };
  }
}

export interface CuotaPeriodo {
  cuota_id: string; departamento_id: string; departamento_numero: string;
  edificio_id: string; edificio_nombre: string; coeficiente: string;
  monto_total_exigible: string; monto_pagado: string; monto_pendiente: string; estado: string;
}

export interface CuotasPeriodo {
  condominio_id: string; periodo: string; moneda: Moneda; emitido: boolean;
  lote_id: string | null; fecha_emision: string | null; total_cuotas: number; cuotas: CuotaPeriodo[];
}

export function consultarCuotasPeriodo(condominioId: string, periodo: string, signal?: AbortSignal): Promise<CuotasPeriodo> {
  const query = new URLSearchParams({ condominio_id: condominioId, periodo });
  return recursoRequest(`/cuotas/por-periodo?${query}`, { signal, cache: "no-store" });
}

export async function emitirLoteCuotas(periodo: string, condominioId: string): Promise<{ ok: boolean; error?: string; total?: number; errorCode?: string; status?: number; incierto?: boolean }> {
  try {
    const res = await fetchProtegido(`/cuotas/emitir-lote`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        condominio_id: condominioId,
        periodo,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      return { ok: true, total: data.total_cuotas_emitidas };
    }
    const err = await res.json();
    return { ok: false, error: obtenerMensajeError(err, "No se pudo emitir el lote."),
      errorCode: obtenerCodigoError(err), status: res.status, incierto: res.status >= 500 || res.status === 408 };
  } catch {
    return { ok: false, error: "No se pudo conectar con la API para emitir el lote.", incierto: true };
  }
}

export function fetchNotificaciones(condominioId?: string | null): Promise<NotificacionLog[]> {
  return recursoRequest(`/notificaciones/logs${contextoQuery(condominioId)}`);
}

export type TipoAlertaNotificacion =
  | "ERROR_DEFINITIVO" | "INTENTOS_AGOTADOS" | "ACEPTACION_INCIERTA"
  | "DESTINATARIO_INVALIDO" | "PROVEEDOR_NO_CONFIGURADO";

export interface AlertaNotificacion {
  id: string;
  notificacion_id: string;
  condominio_id: string;
  departamento_id: string | null;
  departamento_numero: string;
  tipo_evento: string;
  ciclo: number;
  tipo: TipoAlertaNotificacion;
  mensaje: string;
  estado: "ABIERTA" | "ATENDIDA";
  creada_en: string;
  atendida_en: string | null;
  atendida_por: string | null;
}

export function listarAlertasNotificacion(condominioId?: string | null): Promise<AlertaNotificacion[]> {
  return recursoRequest(`/notificaciones/alertas${contextoQuery(condominioId)}`);
}

export function atenderAlertaNotificacion(id: string): Promise<AlertaNotificacion> {
  return recursoRequest(`/notificaciones/alertas/${encodeURIComponent(id)}/atender`, { method: "POST" });
}

export function reenviarNotificacion(id: string, nuevo_destinatario?: string): Promise<NotificacionLog> {
  return recursoRequest(`/notificaciones/reenviar/${encodeURIComponent(id)}`, {
    method: "POST", body: JSON.stringify({ nuevo_destinatario }),
  });
}

export interface DestinoComunicado {
  usuario_id: string; departamento_id: string; edificio_id: string;
  edificio?: string;
  nombre: string; email: string; departamento: string;
}
export interface BorradorComunicado {
  id: string; cantidad: number; creado_en: string; confirmado_en: string | null;
  contenido: {
    titulo: string; mensaje: string; remitente?: string;
    edificio_ids?: string[]; departamento_ids?: string[]; usuario_ids?: string[];
  };
  destinatarios: DestinoComunicado[];
  conteos?: Partial<Record<NotificacionLog["estado"], number>>;
}
export interface PoliticaCorreo { dias: number[]; hora: number; habilitado: boolean }
export interface ContactoSuprimido { email: string; motivo: string; creado_en: string }
export interface OperacionCorreo {
  habilitado: boolean; conteos: Record<string, number>; inciertos: number;
  alertas_abiertas: number; pendiente_desde: string | null; requiere_revision: boolean;
  cola_atrasada: boolean;
  job: { inicio: string; fin: string | null; estado: string } | null;
}
export function audienciaCorreo(cid: string): Promise<DestinoComunicado[]> {
  return recursoRequest(`/notificaciones/audiencia${contextoQuery(cid)}`);
}
export function previsualizarComunicado(datos: {
  condominio_id: string; titulo: string; mensaje: string;
  edificio_ids?: string[]; departamento_ids?: string[]; usuario_ids?: string[];
}): Promise<BorradorComunicado> {
  return recursoRequest("/notificaciones/comunicados/previsualizar", { method: "POST", body: JSON.stringify(datos) });
}
export function confirmarComunicado(id: string): Promise<BorradorComunicado> {
  return recursoRequest(`/notificaciones/comunicados/${encodeURIComponent(id)}/confirmar`, { method: "POST" });
}
export function listarComunicados(cid: string): Promise<BorradorComunicado[]> {
  return recursoRequest(`/notificaciones/comunicados${contextoQuery(cid)}`);
}
export function politicaCorreo(cid: string, datos?: PoliticaCorreo): Promise<PoliticaCorreo> {
  return recursoRequest(`/notificaciones/configuracion/${encodeURIComponent(cid)}`,
    datos ? { method: "PUT", body: JSON.stringify(datos) } : {});
}
export function contactosSuprimidos(cid: string): Promise<ContactoSuprimido[]> {
  return recursoRequest(`/notificaciones/contactos-bloqueados${contextoQuery(cid)}`);
}
export function reactivarContacto(cid: string, email: string, motivo: string): Promise<{ estado: string }> {
  return recursoRequest(`/notificaciones/contactos-bloqueados/${encodeURIComponent(cid)}/reactivar`,
    { method: "POST", body: JSON.stringify({ email, motivo }) });
}
export function operacionCorreo(cid: string): Promise<OperacionCorreo> {
  return recursoRequest(`/notificaciones/operacion${contextoQuery(cid)}`);
}
export function resolverCorreoIncierto(id: string, datos: {
  ciclo: number; intento: number; decision: "ACEPTADO" | "NO_ACEPTADO" | "DESCARTAR";
  referencia: string; message_id?: string; confirmar_no_aceptado?: boolean;
}): Promise<{ estado: string; ciclo: number }> {
  return recursoRequest(`/notificaciones/${encodeURIComponent(id)}/resolver-incierto`,
    { method: "POST", body: JSON.stringify(datos) });
}

// ==============================================================================
// PROVEEDORES Y CONTRATOS (CON-48, CON-49)
// ==============================================================================

export interface Proveedor {
  id: string;
  condominio_id: string;
  ruc: string;
  razon_social: string;
  nombre_comercial: string | null;
  rubro: string;
  contacto_nombre: string;
  contacto_telefono: string;
  contacto_email: string;
  direccion: string | null;
  activo: boolean;
  notas: string | null;
  version: number;
  creado_en: string;
  actualizado_en: string;
}

export interface ProveedorDetalle extends Proveedor {
  total_contratos: number;
  contratos_vigentes: number;
  egresos_vinculados: number;
  incidencias_vinculadas: number;
}

export interface CrearProveedorPayload {
  ruc: string;
  razon_social: string;
  nombre_comercial?: string | null;
  rubro: string;
  contacto_nombre: string;
  contacto_telefono: string;
  contacto_email: string;
  direccion?: string | null;
  notas?: string | null;
}

export interface ActualizarProveedorPayload {
  razon_social?: string;
  nombre_comercial?: string | null;
  rubro?: string;
  contacto_nombre?: string;
  contacto_telefono?: string;
  contacto_email?: string;
  direccion?: string | null;
  activo?: boolean;
  notas?: string | null;
}

export interface DocumentoVersion {
  id: string;
  contrato_id: string;
  version: number;
  archivo_nombre: string;
  archivo_mime: string;
  archivo_tamano_bytes: number;
  hash_sha256: string;
  motivo_reemplazo: string | null;
  subido_por: string;
  subido_en: string;
}

export interface Contrato {
  id: string;
  condominio_id: string;
  proveedor_id: string;
  numero_contrato: string;
  tipo_documento: "CONTRATO_SERVICIO" | "POLIZA_SEGURO" | "ADDENDA" | "ACTA_CONFORMIDAD";
  descripcion: string;
  monto_mensual: string | null;
  moneda: string;
  fecha_inicio: string;
  fecha_fin: string;
  contacto_emergencia: string | null;
  contacto_emergencia_telefono: string | null;
  estado: "VIGENTE" | "POR_VENCER" | "VENCIDO" | "RENOVADO" | "CANCELADO";
  version_actual: number;
  dias_restantes: number;
  tiene_documento: boolean;
  creado_en: string;
  actualizado_en: string;
}

export interface ContratoDetalle extends Contrato {
  proveedor_ruc: string;
  proveedor_razon_social: string;
  versiones: DocumentoVersion[];
}

export interface AvisoContrato {
  id: string;
  contrato_id: string;
  numero_contrato: string;
  proveedor_razon_social: string;
  umbral_dias: number;
  prioridad: "INFORMATIVA" | "PRIORITARIA";
  fecha_fin: string;
  dias_restantes: number;
  fecha_evaluacion: string;
}

export interface CrearContratoPayload {
  numero_contrato: string;
  tipo_documento?: "CONTRATO_SERVICIO" | "POLIZA_SEGURO" | "ADDENDA" | "ACTA_CONFORMIDAD";
  descripcion: string;
  monto_mensual?: string | null;
  moneda?: "PEN" | "USD";
  fecha_inicio: string;
  fecha_fin: string;
  contacto_emergencia?: string | null;
  contacto_emergencia_telefono?: string | null;
}

export function listarProveedores(
  condominioId: string,
  filtros?: { activo?: boolean; rubro?: string; buscar?: string }
): Promise<Proveedor[]> {
  const params = new URLSearchParams();
  if (filtros?.activo !== undefined) params.append("activo", String(filtros.activo));
  if (filtros?.rubro) params.append("rubro", filtros.rubro);
  if (filtros?.buscar) params.append("buscar", filtros.buscar);
  const qs = params.toString();
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/proveedores${qs ? `?${qs}` : ""}`);
}

export function crearProveedor(
  condominioId: string,
  payload: CrearProveedorPayload
): Promise<Proveedor> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/proveedores`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function obtenerProveedor(
  condominioId: string,
  proveedorId: string
): Promise<ProveedorDetalle> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/proveedores/${encodeURIComponent(proveedorId)}`);
}

export function actualizarProveedor(
  condominioId: string,
  proveedorId: string,
  payload: ActualizarProveedorPayload
): Promise<Proveedor> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/proveedores/${encodeURIComponent(proveedorId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listarContratos(
  condominioId: string,
  filtros?: { proveedorId?: string; estado?: string }
): Promise<Contrato[]> {
  const params = new URLSearchParams();
  if (filtros?.proveedorId) params.append("proveedor_id", filtros.proveedorId);
  if (filtros?.estado) params.append("estado", filtros.estado);
  const qs = params.toString();
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/contratos${qs ? `?${qs}` : ""}`);
}

export function listarAvisosContrato(condominioId: string): Promise<AvisoContrato[]> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/avisos-contratos`);
}

export function crearContrato(
  condominioId: string,
  proveedorId: string,
  payload: CrearContratoPayload
): Promise<Contrato> {
  return recursoRequest(
    `/condominios/${encodeURIComponent(condominioId)}/proveedores/${encodeURIComponent(proveedorId)}/contratos`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function obtenerContrato(
  condominioId: string,
  contratoId: string
): Promise<ContratoDetalle> {
  return recursoRequest(`/condominios/${encodeURIComponent(condominioId)}/contratos/${encodeURIComponent(contratoId)}`);
}

export interface ActualizarContratoPayload {
  descripcion?: string;
  monto_mensual?: string | null;
  fecha_inicio?: string;
  fecha_fin?: string;
  contacto_emergencia?: string | null;
  contacto_emergencia_telefono?: string | null;
  estado?: "VIGENTE" | "POR_VENCER" | "VENCIDO" | "RENOVADO" | "CANCELADO";
}

export function actualizarContrato(
  condominioId: string,
  contratoId: string,
  payload: ActualizarContratoPayload
): Promise<Contrato> {
  return recursoRequest(
    `/condominios/${encodeURIComponent(condominioId)}/contratos/${encodeURIComponent(contratoId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export async function subirDocumentoContrato(
  condominioId: string,
  contratoId: string,
  archivo: File,
  motivoReemplazo?: string
): Promise<DocumentoVersion> {
  const formData = new FormData();
  formData.append("archivo", archivo);
  if (motivoReemplazo) formData.append("motivo_reemplazo", motivoReemplazo);

  const headers = getAuthHeaders();
  delete headers["Content-Type"]; // Dejar que el navegador genere el boundary multipart

  const res = await fetchProtegido(
    `/condominios/${encodeURIComponent(condominioId)}/contratos/${encodeURIComponent(contratoId)}/versiones`,
    {
      method: "POST",
      headers,
      body: formData,
    }
  );
  const data = await res.json();
  if (!res.ok) {
    const payload = data.detail && typeof data.detail === "object" ? data.detail : data;
    throw new ApiError(obtenerMensajeError(payload, "No se pudo subir el documento."), res.status, obtenerCodigoError(payload));
  }
  return data;
}

export function urlDescargaDocumentoContrato(
  condominioId: string,
  contratoId: string,
  version: number
): string {
  return `${API_BASE}/condominios/${encodeURIComponent(condominioId)}/contratos/${encodeURIComponent(contratoId)}/versiones/${version}/descargar`;
}

// CON-68: vista de salud y alertas visibles (solo lectura).
export type EstadoComponente = "ok" | "error" | "deshabilitado";
export interface ComponenteSalud { componente: "api" | "postgresql" | "redis" | "correo"; estado: EstadoComponente }
export interface EjecucionJob {
  nombre: string; inicio: string | null; fin: string | null;
  duracion_segundos: number | null;
  resultado: "EN_CURSO" | "COMPLETADO" | "INCOMPLETO" | "SIN_REGISTRO";
}
export interface SaludOperativa {
  perfil: "development" | "production"; estado_general: "ok" | "degradado";
  generado_en: string; componentes: ComponenteSalud[]; jobs: EjecucionJob[];
}
export interface AlertaVisible {
  id: string; componente: "correo" | "job"; operacion: string;
  referencia_diagnostico: { origen_tipo: "CORREO" | "JOB"; origen_id: string; referencia_correlacion: string | null };
  condominio_id: string | null; departamento_numero: string | null; tipo: string; mensaje: string;
  estado: "ABIERTA" | "ATENDIDA"; creada_en: string; atendida_en: string | null;
}
export function consultarSaludOperativa(): Promise<SaludOperativa> {
  return recursoRequest("/monitoreo/salud");
}
export function listarAlertasMonitoreo(
  condominioId: string | null, estado: "ABIERTA" | "ATENDIDA" = "ABIERTA", offset = 0, limit = 50,
): Promise<AlertaVisible[]> {
  const q = new URLSearchParams({ estado, offset: String(offset), limit: String(limit) });
  if (condominioId) q.set("condominio_id", condominioId);
  return recursoRequest(`/monitoreo/alertas?${q}`);
}

// REP-03 / REP-04: cierre mensual y balance PDF.
export type EstadoCierreMensual = "EN_REVISION" | "CERRADO";

export interface DiferenciaCierreMensual {
  codigo: string;
  mensaje: string;
  referencia: string | null;
}

export interface CierreMensualResumen {
  id: string;
  condominio_id: string;
  periodo: string;
  estado: EstadoCierreMensual;
  moneda: "PEN" | "USD";
  total_ingresos: string;
  total_egresos: string;
  total_cuentas_por_cobrar: string;
  saldo_caja: string;
  diferencias: DiferenciaCierreMensual[];
  ejecutado_por: string;
  ejecutado_en: string;
  cerrado_en: string | null;
  hash_contenido: string;
}

export interface ContenidoCierreMensual {
  moneda: "PEN" | "USD";
  condominio: { id: string; nombre: string; moneda: "PEN" | "USD" };
  periodo: string;
  fecha_inicio: string;
  fecha_corte: string;
  generado_en: string;
  resumen: {
    ingresos: string;
    egresos: string;
    flujo_neto: string;
    saldo_caja: string;
    cuentas_por_cobrar: string;
    fondo_reserva?: string | null;
  };
  recaudacion: {
    emitido: string;
    cobrado: string;
    pendiente: string;
    unidades_al_dia: number;
    unidades_deudoras: number;
    detalle_unidades: { unidad: string; estado: "AL_DIA" | "DEUDORA"; deuda: string }[];
  };
  ingresos: {
    total: string;
    detalle: { comprobante_id: string; unidad: string; fecha: string; monto: string; origen: string }[];
  };
  egresos: {
    total: string;
    detalle: { pago_id: string; proveedor: string; concepto: string; fecha: string; monto: string; referencia: string }[];
    reversos: { reverso_id: string; pago_id: string; proveedor: string; concepto: string; fecha: string; monto: string }[];
  };
  caja: {
    total: string;
    cuentas: { cuenta_id: string; referencia: string; moneda: string; saldo: string }[];
  };
  cuentas_por_cobrar: {
    total: string;
    por_antiguedad: Record<string, string>;
    detalle: { unidad: string; periodo: string; fecha_vencimiento: string; monto: string; antiguedad: string }[];
  };
  diferencias: DiferenciaCierreMensual[];
}

export interface CierreMensualDetalle extends CierreMensualResumen {
  contenido: ContenidoCierreMensual;
}

export function listarCierresMensuales(cid: string, offset = 0, limit = 25, signal?: AbortSignal) {
  const query = new URLSearchParams({ offset: String(offset), limit: String(limit) });
  return recursoRequest<{ items: CierreMensualResumen[]; hay_mas: boolean }>(
    `${rutaFinanzasJunta(cid)}/reportes/cierres?${query}`, { cache: "no-store", signal },
  );
}

export function consultarCierreMensual(cid: string, periodo: string, signal?: AbortSignal) {
  return recursoRequest<CierreMensualDetalle>(
    `${rutaFinanzasJunta(cid)}/reportes/cierres/${encodeURIComponent(periodo)}`,
    { cache: "no-store", signal },
  );
}

export function ejecutarCierreMensual(cid: string, periodo: string) {
  return recursoRequest<CierreMensualDetalle>(`${rutaFinanzasJunta(cid)}/reportes/cierres`, {
    method: "POST", body: JSON.stringify({ periodo }),
  });
}

export async function descargarBalanceMensual(cid: string, periodo: string, publicado = false): Promise<void> {
  const response = await fetchProtegido(
    `${rutaFinanzasJunta(cid)}/reportes/${publicado ? "publicados" : "cierres"}/${encodeURIComponent(periodo)}/balance.pdf`,
    { headers: getAuthHeaders() },
  );
  if (!response.ok) {
    throw new Error(obtenerMensajeError(await response.json(), "No se pudo generar el balance."));
  }
  const url = URL.createObjectURL(await response.blob());
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = `Balance_Mensual_${periodo}.pdf`;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface IndicadoresFinancieros {
  periodo: string; moneda: "PEN" | "USD"; generado_en: string; fecha_corte: string; fecha_deuda: string;
  morosidad_porcentaje: string | null; deuda_vencida: string;
  ingresos: string; egresos: string; flujo_neto: string; saldo_caja: string;
  fondo_moras_disponible: string; fondo_reserva: string | null; fondo_reserva_motivo: string;
}

export interface DashboardResumen {
  indicadores: IndicadoresFinancieros;
  comprobantes_pendientes: number; comprobantes_observados: number;
  unidades_activas: number; unidades_inactivas: number; unidades_deudoras: number;
  presupuesto: { estado: "BORRADOR" | "APROBADO"; monto_total: string; moneda: "PEN" | "USD" } | null;
  cuotas_emitidas: number;
  ultimo_cierre: { periodo: string; estado: "EN_REVISION" | "CERRADO"; publicado_en: string | null } | null;
}
export function consultarDashboard(cid: string, periodo: string, signal?: AbortSignal) {
  return recursoRequest<DashboardResumen>(`${rutaFinanzasJunta(cid)}/reportes/resumen?${new URLSearchParams({ periodo })}`, { signal, cache: "no-store" });
}

export interface MovimientoReserva {
  id: string; tipo: "APERTURA" | "APORTE" | "USO" | "REVERSO";
  importe: string; fecha: string; descripcion: string; original_id: string | null; creado_en: string;
}
export interface FondoReserva {
  configurado: boolean; moneda: string; fecha_inicio: string | null; saldo: string | null;
  items: MovimientoReserva[]; hay_mas: boolean;
}
export function consultarFondoReserva(cid: string, offset: number, signal?: AbortSignal) {
  return recursoRequest<FondoReserva>(`${rutaFinanzasJunta(cid)}/reportes/fondo-reserva?offset=${offset}`, { signal, cache: "no-store" });
}
export function registrarReserva(cid: string, datos: object, originalId?: string) {
  const reverso = originalId ? `/${encodeURIComponent(originalId)}/reversos` : "";
  return recursoRequest<MovimientoReserva>(`${rutaFinanzasJunta(cid)}/reportes/fondo-reserva${reverso}`, { method: "POST", body: JSON.stringify(datos) });
}
export interface ReporteMorosidad {
  moneda: string; fecha_corte: string; generado_en: string; total_filas: number; hay_mas: boolean;
  totales: { exigible: string; pagado: string; pendiente: string; vencido: string };
  items: { cuota_id: string; departamento_id: string; unidad: string; periodo: string;
    fecha_vencimiento: string; exigible: string; pagado: string; pendiente: string;
    mora_emitida: string; mora_pendiente: string; capital_pendiente: string; antiguedad: string; estado: string }[];
}
export interface BalancePublicado { periodo: string; publicado_en: string }
export function consultarIndicadores(cid: string, periodo: string, signal?: AbortSignal) {
  return recursoRequest<IndicadoresFinancieros>(`${rutaFinanzasJunta(cid)}/reportes/indicadores?${new URLSearchParams({ periodo })}`, { signal, cache: "no-store" });
}
export function consultarMorosidad(cid: string, filtros: Record<string, string>, signal?: AbortSignal) {
  return recursoRequest<ReporteMorosidad>(`${rutaFinanzasJunta(cid)}/reportes/morosidad?${new URLSearchParams(filtros)}`, { signal, cache: "no-store" });
}
export function publicarBalance(cid: string, periodo: string) {
  return recursoRequest<BalancePublicado>(`${rutaFinanzasJunta(cid)}/reportes/cierres/${encodeURIComponent(periodo)}/publicar`, { method: "POST" });
}
export function listarBalancesPublicados(cid: string, offset: number, signal?: AbortSignal) {
  return recursoRequest<{ items: BalancePublicado[]; hay_mas: boolean }>(`${rutaFinanzasJunta(cid)}/reportes/publicados?offset=${offset}`, { signal, cache: "no-store" });
}
