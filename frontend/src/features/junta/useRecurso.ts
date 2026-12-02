import { useCallback, useEffect, useState } from "react";

export interface Recurso<T> {
  datos: T | null;
  cargando: boolean;
  error: string | null;
  recargar: () => void;
}

/**
 * Carga un recurso remoto y descarta respuestas tardías al desmontar o cambiar de consulta.
 * `cargar` debe ser estable (useCallback): cambiarla dispara una nueva carga.
 */
export function useRecurso<T>(cargar: (() => Promise<T>) | null): Recurso<T> {
  const [datos, setDatos] = useState<T | null>(null);
  const [cargando, setCargando] = useState(cargar !== null);
  const [error, setError] = useState<string | null>(null);
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    if (!cargar) {
      setDatos(null);
      setCargando(false);
      return;
    }
    let vigente = true;
    setCargando(true);
    setError(null);
    cargar()
      .then((resultado) => {
        if (vigente) setDatos(resultado);
      })
      .catch((e: unknown) => {
        if (vigente) setError(e instanceof Error ? e.message : "No se pudo cargar la información.");
      })
      .finally(() => {
        if (vigente) setCargando(false);
      });
    return () => {
      vigente = false;
    };
  }, [cargar, intento]);

  const recargar = useCallback(() => setIntento((v) => v + 1), []);
  return { datos, cargando, error, recargar };
}
