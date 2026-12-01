import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/lib/presupuesto-torres.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 },
});
const { itemsDeTorre, modificarItemDeTorre, nuevoItemDeTorre } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

const items = [
  { ...nuevoItemDeTorre("a", "agua", "piloto"), monto_periodo: "123.45" },
  { ...nuevoItemDeTorre("b", "agua", "b"), monto_periodo: "67.89" },
  nuevoItemDeTorre("comun", "luz", ""),
  { ...nuevoItemDeTorre("explicito", "jardin", ""), metodo_asignacion: "ASIGNACION_EXPLICITA",
    asignaciones_explicitas: { piloto: "10.01", c: "19.99" } },
];

test("cada torre ve sus gastos exclusivos, comunes y solo sus asignaciones explícitas", () => {
  assert.deepEqual(itemsDeTorre(items, "piloto").map((i) => i.id), ["a", "comun", "explicito"]);
  assert.deepEqual(itemsDeTorre(items, "b").map((i) => i.id), ["b", "comun"]);
  assert.equal(itemsDeTorre(items, "").length, items.length);
});

test("editar y cambiar de torre conserva todos los gastos ocultos sin mutar el original", () => {
  const editados = modificarItemDeTorre(items, "a", { monto_periodo: "999.99" });
  assert.equal(itemsDeTorre(editados, "piloto")[0].monto_periodo, "999.99");
  assert.equal(itemsDeTorre(editados, "b")[0].monto_periodo, "67.89");
  assert.equal(editados.length, items.length);
  assert.equal(items[0].monto_periodo, "123.45");
  assert.deepEqual(editados[3].asignaciones_explicitas, { piloto: "10.01", c: "19.99" });
});

test("los ítems nuevos quedan dirigidos a la torre, manteniendo la vista común disponible", () => {
  assert.equal(nuevoItemDeTorre("nuevo", "agua", "b").metodo_asignacion, "DIRECTO_EDIFICIO");
  assert.equal(nuevoItemDeTorre("nuevo", "agua", "b").edificio_id, "b");
  assert.equal(nuevoItemDeTorre("nuevo", "agua", "").metodo_asignacion, "POR_PISOS");
});
