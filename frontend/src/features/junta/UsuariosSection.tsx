"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Select } from "@/components/ui/Field";
import { asignarRolUsuario, cambiarEstadoUsuario, listarUsuarios, revocarRolUsuario, type CandidatoUsuario, type CuentaUsuario, type CuentaUsuarioConRol, type RolContextual } from "@/lib/api";
import { SelectorUsuario } from "./SelectorUsuario";
import { RolUsuarioEditor } from "@/features/junta/RolUsuarioEditor";
import { VinculosUsuarioSection } from "@/features/junta/VinculosUsuarioSection";
import { InvitacionesSection } from "@/features/junta/InvitacionesSection";
import { RelevosSection } from "@/features/junta/RelevosSection";

interface Props {
  condominioId: string | null;
  esSuperAdmin: boolean;
  usuarioActualId: string;
}

const POR_PAGINA = 50;

export function UsuariosSection({ condominioId, esSuperAdmin, usuarioActualId }: Props) {
  const [usuarios, setUsuarios] = useState<CuentaUsuarioConRol[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [pagina, setPagina] = useState(0);
  const [revision, setRevision] = useState(0);
  const [identidad, setIdentidad] = useState<CandidatoUsuario | null>(null);
  const [rolExistente, setRolExistente] = useState<RolContextual>("RESIDENTE");
  const [usuarioVinculosId, setUsuarioVinculosId] = useState<string | null>(null);
  const usuarioVinculos = usuarios.find((usuario) => usuario.id === usuarioVinculosId);

  useEffect(() => {
    if (!condominioId) return;
    let vigente = true;
    setLoading(true);
    setError(null);
    listarUsuarios(condominioId, POR_PAGINA, pagina * POR_PAGINA)
      .then((data) => { if (vigente) setUsuarios(data); })
      .catch((cause) => { if (vigente) setError(cause instanceof Error ? cause.message : "No se pudieron consultar los usuarios."); })
      .finally(() => { if (vigente) setLoading(false); });
    return () => { vigente = false; };
  }, [condominioId, pagina, revision]);

  const actualizar = useCallback(() => {
    setIdentidad(null);
    setRevision((value) => value + 1);
  }, []);

  async function cambiarEstado(usuario: CuentaUsuario) {
    if (!condominioId || !esSuperAdmin || busy) return;
    setBusy(usuario.id);
    setError(null);
    setMensaje(null);
    try {
      const cuenta = await cambiarEstadoUsuario(condominioId, usuario.id, !usuario.esta_activo);
      setUsuarios((actuales) => actuales.map((item) => item.id === cuenta.id ? { ...item, ...cuenta } : item));
      setMensaje(cuenta.esta_activo
        ? `Acceso habilitado para ${cuenta.nombre}. Puede iniciar una nueva sesión.`
        : `Cuenta de ${cuenta.nombre} desactivada. Sus sesiones anteriores han sido invalidadas.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo cambiar el estado.");
    } finally {
      setBusy(null);
    }
  }

  async function guardarRol(usuarioId: string, rol: RolContextual | null): Promise<boolean> {
    if (!condominioId || busy) return false;
    setBusy(`rol:${usuarioId}`);
    setError(null);
    setMensaje(null);
    try {
      const asignacion = rol === null
        ? await revocarRolUsuario(condominioId, usuarioId)
        : await asignarRolUsuario(condominioId, usuarioId, rol);
      setUsuarios((actuales) => actuales.map((item) => item.id === usuarioId
        ? { ...item, rol: asignacion.rol, rol_activo: asignacion.es_activo } : item));
      actualizar();
      setMensaje(asignacion.es_activo
        ? "Rol guardado. El usuario debe iniciar sesión nuevamente para utilizar sus permisos vigentes."
        : "Rol revocado en este condominio. Las sesiones anteriores han sido invalidadas.");
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron actualizar los permisos.");
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function incorporar(event: FormEvent) {
    event.preventDefault();
    if (identidad && await guardarRol(identidad.id, rolExistente)) {
      setIdentidad(null);
      setPagina(0);
    }
  }

  if (!condominioId) {
    return <Alert tone="info">Selecciona un condominio en Configuración para administrar sus usuarios.</Alert>;
  }

  return (
    <div className="space-y-6">
      {error && <Alert tone="danger" title="No se completó la operación">{error}</Alert>}
      {mensaje && <Alert tone="success" title="Resultado">{mensaje}</Alert>}
      <InvitacionesSection key={condominioId} condominioId={condominioId} onCambio={actualizar} />
      <RelevosSection key={`relevos:${condominioId}`} condominioId={condominioId} esSuperAdmin={esSuperAdmin} revision={revision} onCambio={actualizar} />
      {esSuperAdmin && (
        <Card>
          <CardHeader title="Asignar acceso a un usuario existente" description="Busca una cuenta registrada, incluso si todavía no pertenece a este condominio, y elige su rol." />
          <CardBody>
            <form onSubmit={incorporar} className="grid items-end gap-4 sm:grid-cols-3">
              <SelectorUsuario cid={condominioId} uso="ASIGNACION" label="Usuario existente" valor={identidad} onChange={setIdentidad} disabled={busy !== null} revision={revision} />
              <Field label="Rol a asignar" required><Select value={rolExistente} onChange={(event) => setRolExistente(event.target.value as RolContextual)}><option value="ADMIN_JUNTA">Admin / Junta</option><option value="AUDITOR">Auditor</option><option value="RESIDENTE">Residente</option></Select></Field>
              <Button type="submit" disabled={busy !== null || !identidad}>Asignar rol</Button>
            </form>
          </CardBody>
        </Card>
      )}
      <Card>
        <CardHeader title="Usuarios del condominio" description="La cuenta controla el acceso global; el rol determina los permisos en este condominio. Revocar un rol conserva la identidad y sus vínculos." />
        <CardBody>
          <div className="mb-4 flex items-center justify-between gap-3">
            <p className="text-sm text-muted">{esSuperAdmin ? "Puedes activar o desactivar cuentas. El cambio afecta a todos los condominios de esa persona." : "Solo SuperAdmin puede cambiar el estado de las cuentas."}</p>
            <Button variant="secondary" onClick={actualizar} disabled={loading || busy !== null}>Actualizar</Button>
          </div>
          {loading ? <p role="status">Cargando usuarios…</p> : usuarios.length === 0 ? <p>No hay usuarios en esta página.</p> : (
            <div className="panel-registros cinco-filas" role="region" aria-label="Usuarios del condominio" tabIndex={0}>
              <table className="w-full min-w-max text-left text-sm">
                <caption className="sr-only">Usuarios y estado de acceso del condominio</caption>
                <thead><tr className="border-b border-line"><th scope="col" className="p-3">Nombre</th><th scope="col" className="p-3">Correo</th><th scope="col" className="p-3">Documento</th><th scope="col" className="p-3">Estado de cuenta</th><th scope="col" className="p-3">Rol y permisos</th><th scope="col" className="p-3">Departamentos</th>{esSuperAdmin && <th scope="col" className="p-3">Acceso global</th>}</tr></thead>
                <tbody>{usuarios.map((usuario) => (
                  <tr key={usuario.id} className="border-b border-line">
                    <td className="p-3">{usuario.nombre} {usuario.apellido}</td><td className="p-3">{usuario.email}</td><td className="p-3">{usuario.documento_identidad}</td>
                    <td className="p-3"><Badge tone={usuario.esta_activo ? "success" : "neutral"}>{usuario.esta_activo ? "Activo" : "Inactivo"}</Badge></td>
                    <td className="p-3"><RolUsuarioEditor usuario={usuario} esSuperAdmin={esSuperAdmin} esPropio={usuario.id === usuarioActualId} disabled={busy !== null} onGuardar={(rol) => void guardarRol(usuario.id, rol)} onRevocar={() => void guardarRol(usuario.id, null)} /></td>
                    <td className="p-3"><Button variant="secondary" size="sm" disabled={busy !== null} onClick={() => setUsuarioVinculosId(usuario.id)} aria-label={`Gestionar departamentos de ${usuario.nombre} ${usuario.apellido}`}>Gestionar vínculos</Button></td>
                    {esSuperAdmin && <td className="p-3"><Button variant="secondary" disabled={busy !== null} loading={busy === usuario.id} onClick={() => void cambiarEstado(usuario)} aria-label={`${usuario.esta_activo ? "Desactivar" : "Activar"} a ${usuario.nombre} ${usuario.apellido}`}>{usuario.esta_activo ? "Desactivar" : "Activar"}</Button></td>}
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          <div className="mt-4 flex items-center justify-between gap-3">
            <Button variant="secondary" disabled={pagina === 0 || loading || busy !== null} onClick={() => setPagina((value) => value - 1)}>Anterior</Button>
            <span className="text-sm text-muted">Página {pagina + 1}</span>
            <Button variant="secondary" disabled={usuarios.length < POR_PAGINA || loading || busy !== null} onClick={() => setPagina((value) => value + 1)}>Siguiente</Button>
          </div>
        </CardBody>
      </Card>
      {usuarioVinculos && <VinculosUsuarioSection key={`${condominioId}:${usuarioVinculos.id}`} condominioId={condominioId} usuario={usuarioVinculos} onCerrar={() => setUsuarioVinculosId(null)} />}
    </div>
  );
}
