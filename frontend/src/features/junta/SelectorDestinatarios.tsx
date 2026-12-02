import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import type { DestinoComunicado } from "@/lib/api";
import { plural } from "@/features/junta/comunicadosEstados";

export type TipoAudiencia = "todo" | "edificio_ids" | "departamento_ids" | "usuario_ids";

export const TIPOS_AUDIENCIA: { id: TipoAudiencia; label: string; buscar: string }[] = [
  { id: "todo", label: "Todos", buscar: "" },
  { id: "edificio_ids", label: "Edificios", buscar: "Buscar edificio…" },
  { id: "departamento_ids", label: "Departamentos", buscar: "Buscar departamento…" },
  { id: "usuario_ids", label: "Personas", buscar: "Buscar por nombre o correo…" },
];

interface Opcion {
  id: string;
  label: string;
  detalle: string;
  usuarios: Set<string>;
}

/** Agrupa la audiencia elegible según el tipo de filtro que acepta el backend. */
export function opcionesAudiencia(destinos: DestinoComunicado[], tipo: TipoAudiencia): Opcion[] {
  if (tipo === "todo") return [];
  const mapa = new Map<string, Opcion>();
  for (const d of destinos) {
    const id = tipo === "edificio_ids" ? d.edificio_id : tipo === "departamento_ids" ? d.departamento_id : d.usuario_id;
    let opcion = mapa.get(id);
    if (!opcion) {
      opcion =
        tipo === "edificio_ids"
          ? { id, label: d.edificio || "Edificio sin nombre", detalle: "", usuarios: new Set() }
          : tipo === "departamento_ids"
            ? { id, label: `Dpto. ${d.departamento}`, detalle: d.edificio ?? "", usuarios: new Set() }
            : { id, label: d.nombre, detalle: `Dpto. ${d.departamento} · ${d.email}`, usuarios: new Set() };
      mapa.set(id, opcion);
    }
    opcion.usuarios.add(d.usuario_id);
  }
  return Array.from(mapa.values()).sort((a, b) => a.label.localeCompare(b.label, "es", { numeric: true }));
}

/** Personas distintas alcanzadas por la selección actual (un correo por persona). */
export function personasAlcanzadas(destinos: DestinoComunicado[], tipo: TipoAudiencia, ids: string[]): number {
  if (tipo === "todo") return new Set(destinos.map((d) => d.usuario_id)).size;
  const elegidos = new Set(ids);
  const usuarios = new Set<string>();
  for (const d of destinos) {
    const id = tipo === "edificio_ids" ? d.edificio_id : tipo === "departamento_ids" ? d.departamento_id : d.usuario_id;
    if (elegidos.has(id)) usuarios.add(d.usuario_id);
  }
  return usuarios.size;
}

export function SelectorDestinatarios({
  destinos,
  tipo,
  seleccion,
  onChange,
}: {
  destinos: DestinoComunicado[];
  tipo: Exclude<TipoAudiencia, "todo">;
  seleccion: string[];
  onChange: (ids: string[]) => void;
}) {
  const [busqueda, setBusqueda] = useState("");
  const opciones = useMemo(() => opcionesAudiencia(destinos, tipo), [destinos, tipo]);
  const termino = busqueda.trim().toLocaleLowerCase("es");
  const visibles = termino
    ? opciones.filter((o) => `${o.label} ${o.detalle}`.toLocaleLowerCase("es").includes(termino))
    : opciones;
  const elegidos = new Set(seleccion);
  const placeholder = TIPOS_AUDIENCIA.find((t) => t.id === tipo)?.buscar;

  function alternar(id: string) {
    onChange(elegidos.has(id) ? seleccion.filter((x) => x !== id) : [...seleccion, id]);
  }

  return (
    <div className="overflow-hidden rounded-lg border border-line">
      <div className="relative border-b border-line bg-canvas p-2">
        <Search className="pointer-events-none absolute left-5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <Input
          type="search"
          aria-label="Buscar destinatarios"
          placeholder={placeholder}
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          className="pl-9"
        />
      </div>
      {visibles.length === 0 ? (
        <p className="px-3 py-6 text-center text-sm text-muted">Sin resultados.</p>
      ) : (
        <ul className="max-h-64 divide-y divide-line overflow-y-auto" aria-label="Destinatarios disponibles">
          {visibles.map((opcion) => (
            <li key={opcion.id}>
              <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-slate-50">
                <input
                  type="checkbox"
                  className="h-4 w-4 shrink-0 accent-brand-700"
                  checked={elegidos.has(opcion.id)}
                  onChange={() => alternar(opcion.id)}
                />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-ink">{opcion.label}</span>
                  <span className="block truncate text-xs text-muted">
                    {[opcion.detalle, tipo !== "usuario_ids" && plural(opcion.usuarios.size, "persona", "personas")]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-center justify-between gap-2 border-t border-line bg-canvas px-3 py-1.5 text-xs text-muted">
        <span aria-live="polite">{plural(seleccion.length, "seleccionado", "seleccionados")}</span>
        {seleccion.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => onChange([])}>
            Quitar selección
          </Button>
        )}
      </div>
    </div>
  );
}
