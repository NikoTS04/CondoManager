import type { ItemPresupuesto } from "./api";

/** El filtro cambia la vista, nunca el arreglo completo enviado al guardar. */
export function itemsDeTorre(items: ItemPresupuesto[], edificioId: string): ItemPresupuesto[] {
  return items.filter((item) => !edificioId || item.metodo_asignacion === "POR_PISOS" || (
    item.metodo_asignacion === "DIRECTO_EDIFICIO"
      ? item.edificio_id === edificioId
      : Object.hasOwn(item.asignaciones_explicitas ?? {}, edificioId)
  ));
}

export function nuevoItemDeTorre(id: string, conceptoId: string, edificioId: string): ItemPresupuesto {
  return {
    id, concepto_id: conceptoId, monto_periodo: "0.00", seccion: edificioId ? "EDIFICIO" : "AACC",
    tipo_movimiento: "CARGO", metodo_unitario: "EQUITATIVA",
    metodo_asignacion: edificioId ? "DIRECTO_EDIFICIO" : "POR_PISOS",
    edificio_id: edificioId || null,
  };
}

export function modificarItemDeTorre(items: ItemPresupuesto[], id: string, cambios: Partial<ItemPresupuesto>): ItemPresupuesto[] {
  return items.map((item) => item.id === id ? { ...item, ...cambios } : item);
}
