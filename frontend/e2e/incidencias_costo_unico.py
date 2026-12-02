"""Chromium: asignación y resolución reales del portal con API aislada, sin cargos reales."""

import asyncio
import json
import sys
from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

IID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
UID = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
COSTO_ID = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
USUARIO = {
    "id": UID, "email": "junta@costo.test", "nombre": "Junta", "apellido": "Prueba",
    "rol": "ADMIN_JUNTA", "condominio_id": CID, "departamentos": [],
}


def formulario(request):
    mensaje = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {request.headers['content-type']}\r\nMIME-Version: 1.0\r\n\r\n".encode()
        + request.post_data_buffer
    )
    return {
        parte.get_param("name", header="content-disposition"): parte.get_content()
        for parte in mensaje.iter_parts()
    }


async def escenario(browser, url, ancho, metodo):
    page = await browser.new_page(viewport={"width": ancho, "height": 1000})
    page.set_default_timeout(15000)
    errores, asignaciones, resoluciones = [], [], []
    page.on("pageerror", lambda error: errores.append(str(error)))
    await page.add_init_script(
        "localStorage.setItem('condo_token','junta-test');"
        f"localStorage.setItem('condo_user',JSON.stringify({json.dumps(USUARIO)}));"
    )
    ticket = {
        "id": IID, "departamento_id": CID, "ubicacion": "Torre A · Piso 1 · 102",
        "alcance": "EDIFICIO", "categoria": "Iluminación", "descripcion": "Luz averiada",
        "urgencia": "MEDIA", "creado_en": "2026-12-01T12:00:00Z", "tiene_evidencia": False,
        "estado": "REGISTRADO", "version": 1, "categoria_confirmada": None,
        "prioridad": None, "motivo_rechazo": None, "asignacion_actual_id": None,
        "responsable_usuario_id": None, "responsable_proveedor_id": None, "plazo": None,
    }
    costo = {
        "id": COSTO_ID, "incidencia_id": IID, "actor_id": UID, "tipo": "COSTO",
        "descripcion": "Costo único de atención", "publico": False,
        "repuesto": "Balastro LED", "monto_repuesto": "100.00", "monto_mano_obra": "50.00",
        "monto": "150.00", "tiene_evidencia": False,
        "estado_anterior": None, "estado_nuevo": None, "creado_en": "2026-12-01T12:00:00Z",
    }
    reparto = {
        "id": None, "incidencia_id": IID, "actualizacion_id": COSTO_ID,
        "concepto": "Atención de incidencia", "motivo": "Resolución", "alcance": "SELECCIONADOS",
        "metodo": metodo, "monto": "150.00", "moneda": "PEN", "huella": "a" * 64,
        "participantes": [
            {"departamento_id": f"unidad-{i}", "numero": str(i), "edificio": "Torre A",
             "coeficiente": "50.0000", "monto": "75.00"} for i in (102, 103)
        ],
    }
    publicados = []

    async def responder(route):
        request = route.request
        path = urlsplit(request.url).path.split("/api/v1", 1)[-1]
        if request.method == "OPTIONS":
            await route.fulfill(status=204)
            return
        if path == "/auth/me":
            data = USUARIO
        elif path == f"/condominios/{CID}/usuarios":
            data = [{**USUARIO, "esta_activo": True, "rol_activo": True}]
        elif path == f"/condominios/{CID}/proveedores":
            data = []
        elif path == f"/incidencias/{IID}":
            data = ticket
        elif path.endswith("/avisos"):
            data = {"items": [], "hay_mas": False}
        elif path.endswith("/historial"):
            data = {"items": [costo] if ticket["estado"] != "REGISTRADO" else [], "hay_mas": False}
        elif path.endswith("/costo-unico"):
            data = {"costo": costo, "repartos": publicados, "requiere_regularizacion": False}
        elif path.endswith("/asignacion"):
            campos = formulario(request)
            asignaciones.append(campos)
            ticket.update(estado="ASIGNADO", version=2, asignacion_actual_id=IID,
                          responsable_usuario_id=UID, plazo=campos["plazo"])
            data = {"asignacion_id": IID, "incidencia_id": IID, "estado": "ASIGNADO",
                    "version": 2, "avisos_encolados": 1}
        elif path.endswith("/resolucion/previsualizacion"):
            assert json.loads(request.post_data)["metodo"] == metodo
            data = reparto
        elif path.endswith("/resolucion"):
            resoluciones.append(formulario(request))
            ticket.update(estado="RESUELTO", version=3)
            publicados.append({**reparto, "id": IID})
            data = ticket
        else:
            raise AssertionError(f"Solicitud inesperada: {request.method} {path}")
        await route.fulfill(json=data)

    await page.route("**/api/v1/**", responder)
    await page.goto(f"{url}/incidencias/{IID}")
    await page.get_by_label("Responsable*", exact=True).select_option(UID)
    await page.get_by_label("Plazo de atención", exact=False).fill(
        (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
    )
    await page.get_by_label("Repuesto / material", exact=False).fill("Balastro LED")
    await page.get_by_label("Monto del repuesto", exact=False).fill("100.00")
    await page.get_by_label("Monto de mano de obra", exact=False).fill("50.00")
    await expect(page.get_by_text("Total de la incidencia: S/ 150.00", exact=True)).to_be_visible()
    assert await page.locator('input[type="file"][multiple]').count() == 0
    await page.get_by_role("button", name="Confirmar asignación", exact=True).click()
    await expect(page.get_by_role("heading", name="Costo único de la incidencia", exact=True)).to_be_visible()
    assert asignaciones[0]["monto_repuesto"] == "100.00"
    assert asignaciones[0]["monto_mano_obra"] == "50.00"
    assert "monto" not in asignaciones[0]
    assert await page.get_by_role("heading", name="Registrar avance", exact=True).count() == 0
    assert await page.locator('input[inputmode="decimal"]').count() == 0
    await page.get_by_label("Descripción de la resolución", exact=False).fill("Balastro reemplazado.")
    confirmar = page.get_by_role("button", name="Resolver y generar cargos", exact=True)
    await expect(confirmar).to_be_disabled()
    await page.get_by_label("Método de reparto", exact=False).select_option(metodo)
    await page.get_by_role("button", name="Previsualizar reparto", exact=True).click()
    await expect(page.get_by_text("Vista previa del reparto", exact=True)).to_be_visible()
    await expect(page.get_by_text("Torre A · 103", exact=True)).to_be_visible()
    await expect(confirmar).to_be_enabled()
    await confirmar.click()
    await expect(page.get_by_text("Cargos publicados", exact=True)).to_be_visible()
    assert len(resoluciones) == 1
    assert resoluciones[0]["metodo"] == metodo
    assert resoluciones[0]["huella"] == "a" * 64
    assert not {"monto", "repuesto", "monto_repuesto", "monto_mano_obra"} & resoluciones[0].keys()
    assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not errores, errores
    await page.close()


async def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            await escenario(browser, url, 1280, "POR_ALICUOTA")
            await escenario(browser, url, 390, "EQUITATIVA")
        finally:
            await browser.close()
    print("OK: asignación con costo único y resolución con reparto en escritorio y móvil.")


if __name__ == "__main__":
    asyncio.run(main())
