"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { buscarCandidatos, type CandidatoUsuario, type UsoSelector } from "@/lib/api";

const TAMANO = 25;

function etiqueta(persona: CandidatoUsuario) {
  const unidades = persona.unidades.map((u) => `${u.edificio_nombre} · Dpto. ${u.numero}`).join(" / ");
  return `${persona.nombre} ${persona.apellido} · ${unidades || "Sin unidad asignada"} · ${persona.email}`;
}

interface Props {
  cid: string; uso: UsoSelector; label: string; disabled: boolean; revision: number;
  valor: CandidatoUsuario | null; excluir?: string; onChange: (persona: CandidatoUsuario | null) => void;
}

export function SelectorUsuario({ cid, uso, label, disabled, revision, valor, excluir, onChange }: Props) {
  const [q, setQ] = useState("");
  const [pagina, setPagina] = useState(0);
  const [filas, setFilas] = useState<CandidatoUsuario[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [reintento, setReintento] = useState(0);
  useEffect(() => {
    let vigente = true;
    setLoading(true); setError(false); setFilas([]);
    const timer = window.setTimeout(() => {
      buscarCandidatos(cid, uso, q.trim(), TAMANO + 1, pagina * TAMANO)
        .then((data) => { if (vigente) setFilas(data); })
        .catch(() => { if (vigente) setError(true); })
        .finally(() => { if (vigente) setLoading(false); });
    }, q ? 200 : 0);
    return () => { vigente = false; window.clearTimeout(timer); };
  }, [cid, uso, q, pagina, revision, reintento]);

  const opciones = filas.slice(0, TAMANO).filter((p) => p.id !== excluir);
  function cambiarPagina(nueva: number) { onChange(null); setPagina(nueva); }
  return <div className="min-w-0 space-y-2">
    <Input type="search" maxLength={120} aria-label={`Buscar: ${label}`} placeholder="Buscar por nombre o correo" value={q} disabled={disabled}
      onChange={(e) => { onChange(null); setQ(e.target.value); setPagina(0); }}
      onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }} />
    <Field label={label} required><Select value={valor?.id ?? ""} disabled={disabled || loading || error}
      onChange={(e) => onChange(opciones.find((p) => p.id === e.target.value) ?? null)}>
      <option value="">{loading ? "Cargando personas…" : opciones.length ? "Selecciona una persona" : "Sin resultados"}</option>
      {opciones.map((p) => <option key={p.id} value={p.id}>{etiqueta(p)}</option>)}
    </Select></Field>
    {error && <p role="alert" className="text-sm text-danger-700">No se pudo cargar la lista. <Button type="button" size="sm" variant="ghost" onClick={() => setReintento((n) => n + 1)}>Reintentar</Button></p>}
    {(pagina > 0 || filas.length > TAMANO) && <div className="flex flex-wrap items-center gap-2" aria-label={`Páginas: ${label}`}>
      <Button type="button" size="sm" variant="ghost" disabled={disabled || loading || !pagina} onClick={() => cambiarPagina(pagina - 1)}>Anterior</Button>
      <span className="text-xs text-muted">Página {pagina + 1}</span>
      <Button type="button" size="sm" variant="ghost" disabled={disabled || loading || filas.length <= TAMANO} onClick={() => cambiarPagina(pagina + 1)}>Siguiente</Button>
    </div>}
  </div>;
}
