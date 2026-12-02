"""Regresión Chromium de selección/edición por torre con API interceptada.

Ejecutar con el portal iniciado: python frontend/e2e/presupuesto_torres.py URL
No escribe en Supabase; las pruebas PostgreSQL cubren el cálculo del servidor.
"""

import asyncio
import json
import sys
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from con77_aislamiento import PERFIL, A, P
from playwright.async_api import async_playwright, expect

TORRES = [
    {"id": str(i), "condominio_id": A, "nombre_bloque": nombre, "total_pisos": 6}
    for i, nombre in ((1, "Torre piloto"), (2, "Torre B"), (3, "Torre vacía"))
]


async def verificar(url):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for width in (1440, 390):
            page = await browser.new_page(viewport={"width": width, "height": 960})
            page.set_default_timeout(15000)
            errores, guardados, filtros = [], [], []
            page.on("pageerror", lambda error: errores.append(str(error)))
            presupuesto = {
                "id": P, "condominio_id": A, "periodo": "2026-12", "moneda": "PEN",
                "monto_total": "300.00", "fecha_vencimiento": "2026-12-10",
                "estado": "BORRADOR", "version": 1, "aprobado_por": None, "aprobado_en": None,
                "items": [
                    {"id": f"item-{e['id']}", "concepto_id": "concepto", "monto_periodo": monto,
                     "seccion": "EDIFICIO", "tipo_movimiento": "CARGO",
                     "metodo_asignacion": "DIRECTO_EDIFICIO", "edificio_id": e["id"],
                     "metodo_unitario": "EQUITATIVA"}
                    for e, monto in zip(TORRES, ("100.00", "200.00"), strict=False)
                ],
            }
            await page.add_init_script(
                "localStorage.setItem('condo_token','prueba-torres');"
                f"localStorage.setItem('condo_user',JSON.stringify({json.dumps(PERFIL)}));"
                f"localStorage.setItem('condo_active_id','{A}');"
            )

            async def responder(route):
                request = route.request
                parsed = urlsplit(request.url)
                path = parsed.path
                if path.endswith("/auth/me"):
                    data = PERFIL
                elif path.endswith("/condominios"):
                    data = [{"id": A, "nombre": "Condominio de ensayo"}]
                elif path.endswith("/edificios"):
                    data = TORRES
                elif path.endswith("/departamentos"):
                    data = [{"id": f"d-{e['id']}", "edificio_id": e["id"], "numero": "101",
                             "activo": True, "coeficiente_participacion": "50.0000",
                             "saldo_a_favor": "0.00", "estado_financiero": "AL_DIA", "piso": 1}
                            for e in TORRES[:2]]
                elif path.endswith("/conceptos-presupuestales"):
                    data = [{"id": "concepto", "codigo": "LUZ", "descripcion": "Iluminación",
                             "categoria": "SERVICIOS_BASICOS", "activo": True}]
                elif path.endswith(f"/presupuestos/{P}") and request.method == "PUT":
                    guardados.append(request.post_data_json)
                    presupuesto.update(request.post_data_json)
                    presupuesto["version"] += 1
                    data = presupuesto
                elif "/condominios/" in path and "/presupuestos/" in path:
                    presupuesto["periodo"] = path.rsplit("/", 1)[1]
                    presupuesto["fecha_vencimiento"] = presupuesto["periodo"] + "-10"
                    data = presupuesto
                elif path.endswith("/prorrateo"):
                    eid = parse_qs(parsed.query).get("edificio_id", [""])[0]
                    filtros.append(eid)
                    seleccion = [e for e in TORRES if not eid or e["id"] == eid]
                    gastos = [i for i in presupuesto["items"] if not eid or i["edificio_id"] == eid]
                    data = {"version": presupuesto["version"], "estado": "BORRADOR",
                            "monto_total": str(sum((Decimal(i["monto_periodo"]) for i in gastos), Decimal(0))),
                            "edificios": [{"id": e["id"], "nombre": e["nombre_bloque"], "pisos": 6} for e in seleccion],
                            "items": [{**i, "codigo": "LUZ", "descripcion": "Iluminación",
                                       "asignaciones": [{"edificio_id": i["edificio_id"], "monto": i["monto_periodo"],
                                                         "unitario": i["monto_periodo"], "unidades": 1}]} for i in gastos]}
                elif "/fondos-moras" in path:
                    data = {k: "0.00" for k in ("saldo_disponible", "saldo_reservado", "total_aplicado", "mora_pendiente_cobro")}
                else:
                    data = []
                await route.fulfill(json=data)

            await page.route("**/api/v1/**", responder)
            await page.goto(url + "/junta")
            await page.get_by_role("navigation", name="Secciones de Junta").get_by_role("button", name="Presupuesto", exact=True).click()
            selector = page.get_by_label("Torre del presupuesto")
            await expect(selector).to_be_enabled()
            await selector.select_option("1")
            editor = page.get_by_role("region", name="Conceptos del presupuesto")
            await expect(editor.locator("fieldset")).to_have_count(1)
            await editor.get_by_label("Importe del periodo").fill("125.00")
            await selector.select_option("2")
            await expect(editor.get_by_label("Importe del periodo")).to_have_value("200.00")
            await page.get_by_role("button", name="Guardar borrador completo").click()
            await expect(page.get_by_text("Borrador actualizado y persistido correctamente.")).to_be_visible()
            assert len(guardados[-1]["items"]) == 2
            assert [i["monto_periodo"] for i in guardados[-1]["items"]] == ["125.00", "200.00"]
            await page.get_by_role("button", name="Ver prorrateo guardado").click()
            await expect(page.get_by_text("Fondo de Torre B", exact=True)).to_be_visible()
            await expect(page.get_by_role("region", name="Previsualización de prorrateo")).to_be_visible()
            assert filtros[-1] == "2"
            await selector.select_option("3")
            await expect(page.get_by_text("Torre vacía: sin departamentos activos", exact=True)).to_be_visible()
            await page.get_by_label("Concepto a agregar").select_option("concepto")
            await expect(page.get_by_role("button", name="Agregar ítem a esta torre")).to_be_disabled()
            await selector.select_option("1")
            await expect(editor.get_by_label("Importe del periodo")).to_have_value("125.00")
            await page.get_by_role("button", name="Agregar ítem a esta torre").click()
            await expect(editor.locator("fieldset")).to_have_count(2)
            await expect(editor.locator("fieldset").last.get_by_label("Asignación a edificios")).to_have_value("DIRECTO_EDIFICIO")
            await expect(editor.locator("fieldset").last.get_by_label("Edificio", exact=True)).to_have_value("1")
            assert not errores, errores
            await page.close()
            print(f"OK Chromium {width}px: selección, preservación, fondos/reporte y padrón vacío.")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(verificar(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"))
