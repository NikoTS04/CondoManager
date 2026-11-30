"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Select } from "@/components/ui/Field";
import { relevarAcceso, type CandidatoUsuario, type RelevoAcceso } from "@/lib/api";
import { SelectorUsuario } from "./SelectorUsuario";

interface Props {
  condominioId: string; esSuperAdmin: boolean; revision: number; onCambio: () => void;
}

export function RelevosSection({ condominioId, esSuperAdmin, revision, onCambio }: Props) {
  const [tipo, setTipo] = useState<"INQUILINO" | "JUNTA">("INQUILINO");
  const [saliente, setSaliente] = useState<CandidatoUsuario | null>(null);
  const [entrante, setEntrante] = useState<CandidatoUsuario | null>(null);
  const [departamento, setDepartamento] = useState("");
  const [rolSaliente, setRolSaliente] = useState("RESIDENTE");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const operacion = useRef({ huella: "", clave: "" });

  useEffect(() => {
    setSaliente(null); setEntrante(null); setDepartamento("");
  }, [revision]);

  const vinculos = saliente?.unidades.filter((v) => v.tipo_relacion === "INQUILINO") ?? [];
  function elegirSaliente(persona: CandidatoUsuario | null) {
    setSaliente(persona); setDepartamento("");
    if (persona && persona.id === entrante?.id) setEntrante(null);
  }

  async function enviar(event: FormEvent) {
    event.preventDefault();
    if (busy || !saliente || !entrante || saliente.id === entrante.id) return;
    const datos: RelevoAcceso = { tipo, saliente_id: saliente.id, entrante_id: entrante.id };
    if (tipo === "INQUILINO") datos.departamento_id = departamento;
    else datos.rol_saliente = rolSaliente === "REVOCADO" ? null : rolSaliente as "RESIDENTE" | "AUDITOR";
    const huella = JSON.stringify(datos);
    if (operacion.current.huella !== huella) operacion.current = { huella, clave: crypto.randomUUID() };
    setBusy(true); setError(null); setMensaje(null);
    try {
      await relevarAcceso(condominioId, datos, operacion.current.clave);
      setMensaje("Relevo confirmado. Los accesos cambiaron y los avisos quedaron encolados. Se conserva el historial.");
      operacion.current = { huella: "", clave: "" };
      setSaliente(null); setEntrante(null); setDepartamento(""); onCambio();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "No se pudo completar el relevo. Puedes reintentar."); }
    finally { setBusy(false); }
  }

  return <Card>
    <CardHeader title="Relevar accesos" description="El acceso saliente y el entrante cambian juntos. Las cuentas globales y los demás vínculos se conservan." />
    <CardBody className="space-y-4">
      {error && <Alert tone="danger">{error}</Alert>}
      {mensaje && <Alert tone="success">{mensaje}</Alert>}
      <form onSubmit={enviar} className="grid items-end gap-4 sm:grid-cols-2">
        <Field label="Tipo de relevo" required className="sm:col-span-2"><Select disabled={busy} value={tipo} onChange={(e) => { setTipo(e.target.value as typeof tipo); elegirSaliente(null); setEntrante(null); }}><option value="INQUILINO">Inquilino</option>{esSuperAdmin && <option value="JUNTA">Junta directiva</option>}</Select></Field>
        <SelectorUsuario key={tipo} cid={condominioId} uso={tipo === "INQUILINO" ? "SALIENTE_INQUILINO" : "SALIENTE_JUNTA"} label="Usuario saliente" valor={saliente} onChange={elegirSaliente} disabled={busy} revision={revision} />
        <SelectorUsuario cid={condominioId} uso="ENTRANTE" label="Usuario entrante" valor={entrante} onChange={setEntrante} excluir={saliente?.id} disabled={busy} revision={revision} />
        {tipo === "INQUILINO" ? <Field label="Unidad del inquilino" required><Select disabled={busy || !saliente} value={departamento} onChange={(e) => setDepartamento(e.target.value)}><option value="">Selecciona una unidad</option>{vinculos.map((v) => <option key={v.departamento_id} value={v.departamento_id}>{v.edificio_nombre} · Dpto. {v.numero}</option>)}</Select></Field> : <Field label="Acceso final del saliente" required><Select disabled={busy} value={rolSaliente} onChange={(e) => setRolSaliente(e.target.value)}><option value="RESIDENTE">Residente</option><option value="AUDITOR">Auditor</option><option value="REVOCADO">Sin acceso a este condominio</option></Select></Field>}
        <p className="text-xs text-muted sm:col-span-2">Si el entrante es nuevo, invítalo y asígnale acceso antes del relevo. Al retirar al responsable de pago, su designación queda vacía hasta que se configure otra.</p>
        <Button type="submit" loading={busy} disabled={busy || !saliente || !entrante || (tipo === "INQUILINO" && !departamento)}>Confirmar relevo</Button>
      </form>
    </CardBody>
  </Card>;
}
