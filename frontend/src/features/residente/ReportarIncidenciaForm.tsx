"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { ApiError, listarCategoriasIncidencia, registrarIncidencia, type Departamento, type AlertaIncidencia, type AlcanceIncidencia, type RegistroIncidencia } from "@/lib/api";
import { ListaAvisos } from "./AvisosIncidencias";

const CAMPOS = {
  categoria: "Indica el tipo de desperfecto.",
  descripcion: "Describe qué ocurrió.",
  urgencia: "Selecciona un nivel de urgencia.",
};
const MAX_FOTO = 3 * 1024 * 1024;

type Campo = keyof typeof CAMPOS;

export function ReportarIncidenciaForm({ departamento, avisos, onSuccess }: {
  departamento: Departamento; avisos: AlertaIncidencia[]; onSuccess: () => void;
}) {
  const departamentoId = departamento.id;
  const clave = useRef<string>();
  const enCurso = useRef(false);
  const [errores, setErrores] = useState<Partial<Record<Campo, string>>>({});
  const [error, setError] = useState("");
  const [errorFoto, setErrorFoto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [resultado, setResultado] = useState<RegistroIncidencia>();
  const [categorias, setCategorias] = useState<string[]>([]);
  const [errorCategorias, setErrorCategorias] = useState("");
  const [revision, setRevision] = useState(0);
  const [alcance, setAlcance] = useState<AlcanceIncidencia>("EDIFICIO");
  const [categoria, setCategoria] = useState("");
  const [confirmarDuplicado, setConfirmarDuplicado] = useState(false);
  const [duplicadosServidor, setDuplicadosServidor] = useState<AlertaIncidencia[]>([]);
  const [exigeConfirmacion, setExigeConfirmacion] = useState(false);
  const vigente = useRef(true);
  useEffect(() => { vigente.current = true; return () => { vigente.current = false; }; }, []);
  useEffect(() => {
    const control = new AbortController();
    setErrorCategorias("");
    listarCategoriasIncidencia(control.signal)
      .then((r) => { if (!control.signal.aborted) setCategorias(r.items); })
      .catch(() => { if (!control.signal.aborted) setErrorCategorias("No pudimos cargar las categorías de reporte."); });
    return () => control.abort();
  }, [revision]);
  const ubicacion = alcance === "CONDOMINIO" ? "Todo el condominio"
    : `${departamento.edificio_nombre} · Piso ${departamento.piso} · Dpto ${departamento.numero}`;
  const duplicados = Array.from(new Map([...avisos, ...duplicadosServidor].filter((i) =>
    (i.categoria === categoria || i.categoria_confirmada === categoria) &&
    (alcance === "EDIFICIO" || i.alcance === "CONDOMINIO")
  ).map((i) => [i.id, i])).values());
  const hayDuplicados = duplicados.length > 0 || exigeConfirmacion;

  function cambiarContexto() {
    setConfirmarDuplicado(false);
    setDuplicadosServidor([]);
    setExigeConfirmacion(false);
    setError("");
  }

  async function enviar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (enCurso.current || !categorias.length || errorCategorias) return;
    const form = event.currentTarget;
    const datos = new FormData(form);
    const pendientes: Partial<Record<Campo, string>> = {};
    for (const campo of Object.keys(CAMPOS) as Campo[]) {
      const valor = String(datos.get(campo) ?? "").trim();
      if (!valor) pendientes[campo] = CAMPOS[campo];
      datos.set(campo, valor);
    }
    setErrores(pendientes);
    setError("");
    const primerError = Object.keys(pendientes)[0];
    if (primerError) {
      const control = form.elements.namedItem(primerError);
      if (control instanceof HTMLElement) control.focus();
      return;
    }
    if (hayDuplicados && !confirmarDuplicado) {
      setError("Revisa el reporte abierto y confirma si deseas reportar de todas formas.");
      form.querySelector<HTMLInputElement>('input[name="confirmar-duplicado"]')?.focus();
      return;
    }

    if (!(datos.get("evidencia") as File | null)?.name) datos.delete("evidencia");
    datos.set("departamento_id", departamentoId);
    datos.set("alcance", alcance);
    datos.set("confirmar_duplicado", String(hayDuplicados && confirmarDuplicado));
    datos.delete("confirmar-duplicado");
    enCurso.current = true;
    setEnviando(true);
    try {
      clave.current ??= crypto.randomUUID();
      const respuesta = await registrarIncidencia(datos, clave.current);
      if (!vigente.current) return;
      setResultado(respuesta);
      onSuccess();
    } catch (err) {
      if (!vigente.current) return;
      if (err instanceof ApiError && err.errorCode === "INCIDENCIA_DUPLICADA") {
        setExigeConfirmacion(true);
        setConfirmarDuplicado(false);
        const items = err.detalles?.items;
        if (Array.isArray(items)) setDuplicadosServidor(items as AlertaIncidencia[]);
      }
      setError(err instanceof ApiError ? err.message : "No pudimos enviar el reporte. Inténtalo de nuevo.");
    } finally {
      enCurso.current = false;
      if (vigente.current) setEnviando(false);
    }
  }

  return (
    <Card className="max-w-3xl">
      <CardHeader
        title="Reportar una incidencia"
        description="Describe el desperfecto para que la administración pueda revisarlo."
      />
      <CardBody>
        {resultado ? (
          <div className="space-y-4">
            <Alert tone="success" title="Incidencia registrada">
              {resultado.alcance === "CONDOMINIO" && <p className="mb-2 font-medium">Reportada para todo el condominio.</p>}
              <Link className="font-medium underline underline-offset-2" href={`/incidencias/${resultado.id}`}>
                Ver reporte
              </Link>
            </Alert>
            {resultado.advertencia_evidencia && (
              <Alert tone="warning" title="El reporte quedó guardado sin foto">
                {resultado.advertencia_evidencia}
              </Alert>
            )}
            <Button variant="secondary" onClick={() => {
              clave.current = undefined;
              setErrorFoto("");
              setResultado(undefined);
              setCategoria("");
              setAlcance("EDIFICIO");
              cambiarContexto();
            }}>
              Reportar otra incidencia
            </Button>
          </div>
        ) : (
          <form
            noValidate
            onSubmit={enviar}
            onChange={() => { clave.current = undefined; }}
          >
            <fieldset disabled={enviando} className="grid gap-4 sm:grid-cols-2">
              <Field label="Alcance del reporte" required>
                <Select value={alcance} onChange={(e) => { setAlcance(e.target.value as AlcanceIncidencia); cambiarContexto(); }}>
                  <option value="EDIFICIO">Mi torre</option>
                  <option value="CONDOMINIO">Todo el condominio</option>
                </Select>
              </Field>
              <Field label="Ubicación automática" hint="Se registra desde tu unidad vinculada; no necesitas escribirla.">
                <Input readOnly value={ubicacion} />
              </Field>
              {alcance === "CONDOMINIO" && <Alert tone="info" className="sm:col-span-2" title="Reporte para todo el condominio">Los residentes verán un aviso general para evitar reportar el mismo desperfecto.</Alert>}
              <Field label="Categoría" required error={errores.categoria}>
                <Select name="categoria" value={categoria} disabled={!categorias.length || !!errorCategorias}
                  onChange={(e) => { setCategoria(e.target.value); cambiarContexto(); }}>
                  <option value="" disabled>{categorias.length ? "Selecciona una categoría" : "Cargando categorías…"}</option>
                  {categorias.map((c) => <option key={c} value={c}>{c}</option>)}
                </Select>
              </Field>
              {errorCategorias && <Alert tone="danger" className="sm:col-span-2" action={<Button variant="secondary" onClick={() => setRevision((r) => r + 1)}>Reintentar categorías</Button>}>{errorCategorias}</Alert>}
              {hayDuplicados && <div className="space-y-3 sm:col-span-2">
                <Alert tone="warning" title="Posible duplicado: ya existe un reporte abierto">
                  <ListaAvisos items={duplicados} />
                </Alert>
                <label className="flex min-h-11 items-center gap-3 text-sm">
                  <input type="checkbox" name="confirmar-duplicado" checked={confirmarDuplicado} onChange={(e) => setConfirmarDuplicado(e.target.checked)} />
                  Confirmo que deseo reportar de todas formas
                </label>
              </div>}
              <Field label="Descripción" hint="Describe el desperfecto y cualquier detalle del lugar. La ubicación de tu unidad ya se registra automáticamente." className="sm:col-span-2" required error={errores.descripcion}>
                <Textarea name="descripcion" maxLength={2000} placeholder="Cuéntanos qué pasó." />
              </Field>
              <Field label="Urgencia" required error={errores.urgencia}>
                <Select name="urgencia" defaultValue="">
                  <option value="" disabled>Selecciona una opción</option>
                  <option value="BAJA">Baja</option>
                  <option value="MEDIA">Media</option>
                  <option value="ALTA">Alta</option>
                  <option value="URGENTE">Urgente</option>
                </Select>
              </Field>
              <Field label="Foto opcional" hint="JPEG o PNG de hasta 3 MiB." error={errorFoto}>
                <Input
                  name="evidencia"
                  type="file"
                  accept="image/jpeg,image/png"
                  onChange={(event) => {
                    const foto = event.target.files?.[0];
                    setErrorFoto("");
                    if (!foto) return;
                    if ((foto.type && !["image/jpeg", "image/png"].includes(foto.type)) || foto.size > MAX_FOTO) {
                      event.target.value = "";
                      setErrorFoto("Usa un JPEG o PNG de hasta 3 MiB. Puedes enviar el reporte sin foto.");
                    }
                  }}
                />
              </Field>
              {error && <Alert tone="danger" className="sm:col-span-2">{error}</Alert>}
              <div className="sm:col-span-2 sm:text-right">
                <Button type="submit" disabled={!categorias.length || !!errorCategorias} loading={enviando} loadingText="Enviando…" className="w-full sm:w-auto">
                  Enviar reporte
                </Button>
              </div>
            </fieldset>
          </form>
        )}
      </CardBody>
    </Card>
  );
}
