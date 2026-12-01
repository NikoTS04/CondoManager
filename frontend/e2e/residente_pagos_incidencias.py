"""Chromium contra build real, API interceptada: ninguna escritura a Supabase."""

import asyncio
import json
import sys
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from con14_estado_cuenta import A, B, CID, USER, cuenta

CATEGORIAS = ["Iluminación", "Ascensores", "Plomería y filtraciones", "Electricidad",
              "Limpieza", "Seguridad y portones", "Áreas comunes", "Otros"]
AVISO = {"id": CID, "categoria": "Iluminación", "categoria_confirmada": None,
         "ubicacion": "Todo el condominio", "alcance": "CONDOMINIO", "estado": "REGISTRADO",
         "creado_en": "2026-12-01T12:00:00Z"}


def multipart(req):
    mensaje = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {req.headers['content-type']}\r\nMIME-Version: 1.0\r\n\r\n".encode()
        + req.post_data_buffer
    )
    campos = {}
    for parte in mensaje.iter_parts():
        nombre = parte.get_param("name", header="content-disposition")
        if nombre != "archivo_voucher":
            campos.setdefault(nombre, []).append(parte.get_content())
    return campos


async def escenario(browser, url, width, fallo=False):
    page = await browser.new_page(viewport={"width": width, "height": 1000})
    page.set_default_timeout(15000)
    errores, pagos, reportes = [], [], []
    estado = {"fallo": fallo, "avisos": True, "conflicto": False}
    page.on("pageerror", lambda e: errores.append(str(e)))
    await page.add_init_script(
        f"localStorage.setItem('condo_token','residente-test');localStorage.setItem('condo_user',JSON.stringify({json.dumps(USER)}));"
    )

    async def responder(route):
        req = route.request
        p = urlsplit(req.url)
        path = p.path.split("/api/v1", 1)[-1]
        q = parse_qs(p.query)
        if req.method == "OPTIONS":
            await route.fulfill(status=204)
            return
        if path == "/auth/me":
            data = USER
        elif path == "/cuotas/departamentos":
            data = [{"id": uid, "condominio_id": CID, "edificio_id": CID,
                     "edificio_nombre": "Torre de prueba", "numero": num, "piso": piso,
                     "activo": True, "coeficiente": "50.0000", "saldo_a_favor": "0.00",
                     "estado_financiero": "AL_DIA", "deuda_vencida": "0.00"}
                    for uid, num, piso in ((A, "102", 1), (B, "504", 5))]
        elif path.endswith("/estado-cuenta"):
            data = cuenta(path.split("/")[-2], q)
        elif path == "/pagos/cuotas-pendientes":
            if estado["fallo"]:
                await route.fulfill(status=503, json={"mensaje": "Consulta fallida de prueba"})
                return
            uid = q["departamento_id"][0]
            data = {"departamento_id": uid, "condominio_id": CID, "moneda": "PEN",
                    "total_pendiente": "239.75" if uid == A else "0.00",
                    "total_pagable": "239.75" if uid == A else "0.00",
                    "cuotas": [{"cuota_id": f"cuota-{i}", "periodo": mes,
                                "concepto": f"Cuota de mantenimiento {mes}",
                                "monto_total_exigible": monto, "monto_pagado": "0.00",
                                "monto_pendiente": monto, "monto_pagable": monto,
                                "fecha_emision": mes + "-01", "fecha_vencimiento": mes + "-10", "estado": "PENDIENTE"}
                               for i, mes, monto in ((1, "2026-11", "139.65"), (2, "2026-12", "100.10"))] if uid == A else []}
        elif path == "/pagos/cargos-incidencias":
            data = [{"id": "cargo-1", "incidencia_id": CID, "actualizacion_id": CID,
                     "concepto": "Reparación portón", "moneda": "PEN", "monto": "35.01",
                     "pagado": "0.00", "pendiente": "35.01", "estado": "PENDIENTE"}]
        elif path == "/pagos/reportar":
            pagos.append(multipart(req))
            data = {"codigo": "COMPROBANTE_RECIBIDO"}
        elif path == "/incidencias/categorias":
            data = {"items": CATEGORIAS}
        elif path == "/incidencias/alertas":
            data = {"items": [AVISO] if estado["avisos"] else [], "hay_mas": False}
        elif path == "/incidencias/mis-reportes":
            data = {"items": [], "hay_mas": False}
        elif path == "/incidencias" and req.method == "POST":
            campos = multipart(req)
            reportes.append(campos)
            if estado["conflicto"] and campos["confirmar_duplicado"] == ["false"]:
                await route.fulfill(status=409, json={"error_code": "INCIDENCIA_DUPLICADA",
                    "mensaje": "Hay un reporte nuevo. Confirma para continuar.", "detalles": {"items": [AVISO]}})
                return
            data = {**AVISO, "departamento_id": A, "descripcion": campos["descripcion"][0],
                    "urgencia": "MEDIA", "tiene_evidencia": False, "advertencia_evidencia": None,
                    "alcance": campos["alcance"][0]}
        else:
            data = []
        await route.fulfill(json=data)

    await page.route("**/api/v1/**", responder)
    await page.goto(url + "/residente", timeout=45000)

    async def navegar(nombre):
        if width < 640:
            await page.get_by_role("navigation", name="Navegación móvil del residente").get_by_role("button", name=nombre, exact=True).click()
        else:
            await page.get_by_role("tab", name=nombre, exact=True).click()

    await navegar("Pagos")
    if fallo:
        await expect(page.get_by_text("No pudimos consultar tus cuotas pendientes.", exact=True)).to_be_visible()
        await expect(page.get_by_role("button", name="Reportar Pago", exact=True)).to_be_disabled()
        estado["fallo"] = False
        await page.get_by_role("button", name="Reintentar", exact=True).click()
    await expect(page.get_by_text("Deuda total: S/ 274.76", exact=True)).to_be_visible()
    await page.get_by_role("radio", name="Pago completo", exact=True).check()
    await expect(page.get_by_text("Total seleccionado: S/ 239.75", exact=True)).to_be_visible()
    await page.get_by_role("radio", name="Pago en partes", exact=True).check()
    await page.get_by_role("checkbox", name="Cuota de mantenimiento 2026-11", exact=False).check()
    await expect(page.get_by_text("Total seleccionado: S/ 139.65", exact=True)).to_be_visible()
    assert await page.locator('input[inputmode="decimal"]').count() == 0
    await page.get_by_label("Número de Operación Bancaria", exact=False).fill("123456")
    await page.locator('input[type="file"]').set_input_files({"name": "pago.png", "mimeType": "image/png", "buffer": b"voucher interceptado"})
    await page.get_by_role("button", name="Reportar Pago", exact=True).click()
    await expect(page.get_by_role("dialog")).to_contain_text("139.65")
    await page.get_by_role("button", name="Confirmar y enviar", exact=True).click()
    await expect(page.get_by_text("Comprobante recibido", exact=True)).to_be_visible()
    assert pagos[0]["monto"] == ["139.65"] and "cargos_incidencia_ids" not in pagos[0]
    await page.get_by_label("Destino del comprobante").select_option("INCIDENCIAS")
    await page.get_by_role("radio", name="Pago completo", exact=True).check()
    await expect(page.get_by_text("Total seleccionado: S/ 35.01", exact=True)).to_be_visible()
    await page.get_by_label("Número de Operación Bancaria", exact=False).fill("987654")
    await page.locator('input[type="file"]').set_input_files({"name": "pago2.png", "mimeType": "image/png", "buffer": b"voucher interceptado"})
    await page.get_by_role("button", name="Reportar Pago", exact=True).click()
    await page.get_by_role("button", name="Confirmar y enviar", exact=True).click()
    await expect(page.get_by_text("Comprobante recibido", exact=True)).to_be_visible()
    assert pagos[1]["monto"] == ["35.01"] and pagos[1]["cargos_incidencia_ids"] == ["cargo-1"]
    await page.get_by_label("Departamento:", exact=True).select_option(B)
    await expect(page.get_by_role("button", name="Reportar Pago", exact=True)).to_be_disabled()
    await expect(page.get_by_text("Total seleccionado: S/ 0.00", exact=True)).to_be_visible()
    await page.evaluate("""() => {
      const original = window.fetch;
      window.fetch = async (...args) => {
        const response = await original(...args);
        if (window.__retenerCuotas && String(args[0]).includes('/pagos/cuotas-pendientes') && String(args[0]).includes('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa')) {
          window.__retenerCuotas = false;
          await new Promise(resolve => window.__liberarCuotas = resolve);
        }
        return response;
      };
      window.__retenerCuotas = true;
    }""")
    await page.get_by_label("Departamento:", exact=True).select_option(A)
    await page.wait_for_function("typeof window.__liberarCuotas === 'function'")
    await page.get_by_label("Departamento:", exact=True).select_option(B)
    await expect(page.get_by_text("No tienes obligaciones pendientes pagables en este grupo.", exact=True)).to_be_visible()
    await page.evaluate("window.__liberarCuotas()")
    await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    await expect(page.get_by_role("checkbox", name="Cuota de mantenimiento 2026-11", exact=False)).to_have_count(0)
    await expect(page.get_by_role("button", name="Reportar Pago", exact=True)).to_be_disabled()
    await page.get_by_label("Departamento:", exact=True).select_option(A)

    await navegar("Incidencias")
    await expect(page.get_by_text("Reportado para todo el condominio", exact=True)).to_be_visible()
    await page.get_by_role("button", name="Reportar incidencia", exact=True).click()
    ubicacion = page.get_by_label("Ubicación automática")
    await expect(ubicacion).to_have_value("Torre de prueba · Piso 1 · Dpto 102")
    assert await ubicacion.get_attribute("readonly") is not None
    await page.get_by_label("Categoría", exact=False).select_option("Iluminación")
    await expect(page.get_by_text("Posible duplicado: ya existe un reporte abierto", exact=True)).to_be_visible()
    await page.get_by_label("Descripción", exact=False).fill("Luz apagada en el pasillo del piso 4")
    await page.get_by_label("Urgencia", exact=False).select_option("MEDIA")
    await page.get_by_label("Alcance del reporte", exact=False).select_option("CONDOMINIO")
    await expect(ubicacion).to_have_value("Todo el condominio")
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    assert reportes == []
    await page.get_by_role("checkbox", name="Confirmo que deseo reportar de todas formas").check()
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    await expect(page.get_by_text("Reportada para todo el condominio.", exact=True)).to_be_visible()
    assert reportes[0]["alcance"] == ["CONDOMINIO"]
    assert reportes[0]["confirmar_duplicado"] == ["true"] and "ubicacion" not in reportes[0]

    # Un reporte creado por otra sesión después de cargar avisos devuelve 409 y
    # permite confirmar conservando la descripción, sin simular un éxito.
    estado["avisos"], estado["conflicto"] = False, True
    await page.get_by_role("button", name="Volver a mis reportes", exact=True).click()
    await page.get_by_role("button", name="Actualizar avisos", exact=True).click()
    await expect(page.get_by_text("No hay reportes abiertos compartidos en tu torre o condominio.", exact=True)).to_be_visible()
    await page.get_by_role("button", name="Reportar incidencia", exact=True).click()
    await page.get_by_label("Categoría", exact=False).select_option("Iluminación")
    await page.get_by_label("Descripción", exact=False).fill("Incidencia posterior")
    await page.get_by_label("Urgencia", exact=False).select_option("MEDIA")
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    await expect(page.get_by_role("checkbox", name="Confirmo que deseo reportar de todas formas")).to_be_visible()
    await expect(page.get_by_label("Descripción", exact=False)).to_have_value("Incidencia posterior")
    await page.get_by_role("checkbox", name="Confirmo que deseo reportar de todas formas").check()
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    await expect(page.get_by_text("Incidencia registrada", exact=True)).to_be_visible()
    assert len(reportes) == 3 and reportes[-1]["confirmar_duplicado"] == ["true"]
    assert not errores, errores
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Desborde horizontal"
    print(f"OK Chromium {width}px: selección completa/parcial, dos destinos, unidad, ubicación, alcance y duplicado tardío.")
    await page.close()


async def main(url):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        await escenario(browser, url, 1440, fallo=True)
        await escenario(browser, url, 390)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"))
