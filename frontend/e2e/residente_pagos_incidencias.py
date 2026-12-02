"""Chromium contra build real, API interceptada: ninguna escritura a Supabase."""

import asyncio
import json
import sys
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

from con14_estado_cuenta import CID, USER, A, B, cuenta
from playwright.async_api import async_playwright, expect

CATEGORIAS = [
    "Iluminación",
    "Ascensores",
    "Plomería y filtraciones",
    "Electricidad",
    "Limpieza",
    "Seguridad y portones",
    "Áreas comunes",
    "Otros",
]
AVISO = {
    "id": CID,
    "categoria": "Iluminación",
    "categoria_confirmada": None,
    "ubicacion": "Todo el condominio",
    "alcance": "CONDOMINIO",
    "estado": "REGISTRADO",
    "creado_en": "2026-12-01T12:00:00Z",
}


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
    errores, pagos, reportes, simulaciones = [], [], [], []
    estado = {"fallo": fallo, "avisos": True, "conflicto": False, "coberturas": [], "fallo_cobertura": False,
              "reservas_hechas": [], "fallo_reserva": True, "reserva_pagada": False}
    claves = []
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
            data = [
                {
                    "id": uid,
                    "condominio_id": CID,
                    "edificio_id": CID,
                    "edificio_nombre": "Torre de prueba",
                    "numero": num,
                    "piso": piso,
                    "activo": True,
                    "coeficiente": "50.0000",
                    "saldo_a_favor": "0.00",
                    "estado_financiero": "AL_DIA",
                    "deuda_vencida": "0.00",
                }
                for uid, num, piso in ((A, "102", 1), (B, "504", 5))
            ]
        elif path.endswith("/estado-cuenta"):
            data = cuenta(path.split("/")[-2], q)
        elif path == "/pagos/canales":
            data = [{"codigo": c, "nombre": n, "longitudes": [l], "patron": f"^[0-9]{{{l}}}$", "ayuda": f"Ingresa los {l} dígitos de tu operación {n}."}
                    for c,n,l in (("YAPE","Yape",8),("PLIN","Plin",8),("BCP","BCP",6),("INTERBANK","Interbank",7),("BBVA","BBVA",6),("SCOTIABANK","Scotiabank",10))]
        elif path == "/pagos/coberturas":
            if estado["fallo_cobertura"]:
                await route.fulfill(status=503, json={"mensaje":"Cobertura no disponible"})
                return
            data = {"departamento_id":q["departamento_id"][0],"coberturas":estado["coberturas"] if q["departamento_id"][0]==A else []}
        elif path.startswith("/pagos/solvencia/"):
            data = {"departamento_id":path.split("/")[-1],"saldo_vencido":"0.00","habilitado_reservas":True}
        elif path == "/areas":
            data = [{"id":CID,"nombre":"Parrilla de prueba","descripcion":"Turno de prueba","costo_reserva":"25.00","moneda":"PEN",
                     "zona_horaria":"America/Lima","hora_apertura":"08:00","hora_cierre":"22:00","tiempo_maximo_horas":4,"aforo_maximo":10,"esta_activa":True}]
        elif path.endswith("/disponibilidad"):
            data=[]
        elif path == "/reservas" and req.method == "POST":
            if estado["fallo_reserva"]:
                estado["fallo_reserva"]=False
                await route.fulfill(status=409,json={"error_code":"HORARIO_NO_DISPONIBLE","mensaje":"Horario ocupado de prueba"})
                return
            data={**req.post_data_json,"id":"reserva-creada","area_nombre":"Parrilla de prueba","costo_reserva":"25.00","moneda":"PEN","zona_horaria":"America/Lima","estado":"CONFIRMADA","estado_pago":"PENDIENTE","creado_en":"2026-12-02T12:00:00Z"}
            estado["reservas_hechas"].append(data)
            await route.fulfill(status=201,json=data)
            return
        elif path == "/reservas":
            data=estado["reservas_hechas"]
        elif path == "/pagos/cuotas-pendientes":
            if estado["fallo"]:
                await route.fulfill(status=503, json={"mensaje": "Consulta fallida de prueba"})
                return
            uid = q["departamento_id"][0]
            data = {
                "departamento_id": uid,
                "condominio_id": CID,
                "moneda": "PEN",
                "total_pendiente": "239.75" if uid == A else "0.00",
                "total_pagable": "239.75" if uid == A else "0.00",
                "cuotas": [
                    {
                        "cuota_id": f"cuota-{i}",
                        "periodo": mes,
                        "concepto": f"Cuota de mantenimiento {mes}",
                        "monto_total_exigible": monto,
                        "monto_pagado": "0.00",
                        "monto_pendiente": monto,
                        "monto_pagable": monto,
                        "fecha_emision": mes + "-01",
                        "fecha_vencimiento": mes + "-10",
                        "estado": "PENDIENTE",
                    }
                    for i, mes, monto in ((1, "2026-11", "139.65"), (2, "2026-12", "100.10"))
                ]
                if uid == A
                else [],
            }
        elif path == "/pagos/cargos-incidencias":
            data = [
                {
                    "id": "cargo-1",
                    "incidencia_id": CID,
                    "actualizacion_id": CID,
                    "concepto": "Reparación portón",
                    "moneda": "PEN",
                    "monto": "35.01",
                    "pagado": "0.00",
                    "pendiente": "35.01",
                    "estado": "PENDIENTE",
                }
            ]
        elif path == "/pagos/reservas-pendientes":
            data = (
                [
                    {
                        "reserva_id": f"reserva-{i}",
                        "concepto": f"Reserva de Parrilla {i}",
                        "fecha_reserva": "2027-01-15",
                        "hora_inicio": "14:00:00",
                        "hora_fin": "16:00:00",
                        "moneda": "PEN",
                        "pendiente": "25.00",
                    }
                    for i in (1, 2)
                ]
                if q["departamento_id"][0] == A and not estado["reserva_pagada"]
                else []
            )
        elif path == "/pagos/en-linea":
            simulaciones.append(req.post_data_json)
            claves.append(req.headers["idempotency-key"])
            if len(simulaciones) == 1:
                await route.fulfill(status=503, json={"mensaje": "Reintento de red de prueba"})
                return
            estado["coberturas"].extend({"tipo":"RESERVAS","obligacion_id":rid,"comprobante_id":"pago-online","estado":"EN_REVISION","conflicto":False} for rid in req.post_data_json["reserva_ids"])
            data = {"codigo": "COMPROBANTE_RECIBIDO","comprobante_id":"pago-online","numero_operacion":"00123456","estado":"EN_REVISION"}
        elif path == "/pagos/reportar":
            pagos.append(multipart(req))
            tipo="INCIDENCIAS" if pagos[-1].get("cargos_incidencia_ids") else "CUOTAS"
            rid=f"manual-{len(pagos)}"
            estado["coberturas"].extend({"tipo":tipo,"obligacion_id":destino,"comprobante_id":rid,"estado":"EN_REVISION","conflicto":False} for destino in pagos[-1].get("cargos_incidencia_ids",[A]))
            data = {"codigo": "COMPROBANTE_RECIBIDO","comprobante_id":rid,"numero_operacion":pagos[-1]["numero_operacion"][0],"estado":"EN_REVISION"}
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
                await route.fulfill(
                    status=409,
                    json={
                        "error_code": "INCIDENCIA_DUPLICADA",
                        "mensaje": "Hay un reporte nuevo. Confirma para continuar.",
                        "detalles": {"items": [AVISO]},
                    },
                )
                return
            data = {
                **AVISO,
                "departamento_id": A,
                "descripcion": campos["descripcion"][0],
                "urgencia": "MEDIA",
                "tiene_evidencia": False,
                "advertencia_evidencia": None,
                "alcance": campos["alcance"][0],
            }
        else:
            data = []
        await route.fulfill(json=data)

    await page.route("**/api/v1/**", responder)
    await page.goto(url + "/residente", timeout=45000)

    async def navegar(nombre):
        if width < 640:
            await (
                page.get_by_role("navigation", name="Navegación móvil del residente")
                .get_by_role("button", name=nombre, exact=True)
                .click()
            )
        else:
            await page.get_by_role("tab", name=nombre, exact=True).click()

    await navegar("Pagos")
    if fallo:
        await expect(
            page.get_by_text("No pudimos consultar tus cuotas pendientes.", exact=True)
        ).to_be_visible()
        await expect(page.get_by_role("button", name="Reportar Pago", exact=True)).to_be_disabled()
        estado["fallo"] = False
        await page.get_by_role("button", name="Reintentar", exact=True).click()
    await expect(page.get_by_text("Deuda total: S/ 324.76", exact=True)).to_be_visible()
    await page.get_by_role("radio", name="Pago completo", exact=True).check()
    await expect(page.get_by_text("Total seleccionado: S/ 239.75", exact=True)).to_be_visible()
    await page.get_by_role("radio", name="Pago en partes", exact=True).check()
    await page.get_by_role("checkbox", name="Cuota de mantenimiento 2026-11", exact=False).check()
    await expect(page.get_by_text("Total seleccionado: S/ 139.65", exact=True)).to_be_visible()
    assert await page.locator('input[inputmode="decimal"]').count() == 0
    await page.get_by_label("Canal o Banco de Pago").select_option("BCP")
    await page.get_by_label("Número de Operación Bancaria", exact=False).fill("123456")
    await page.get_by_label("Fecha de Operación",exact=False).fill("2026-11-25")
    await page.locator('input[type="file"]').set_input_files(
        {"name": "pago.png", "mimeType": "image/png", "buffer": b"voucher interceptado"}
    )
    await page.get_by_role("button", name="Reportar Pago", exact=True).click()
    await expect(page.get_by_role("dialog")).to_contain_text("139.65")
    await page.get_by_role("button", name="Confirmar y enviar", exact=True).click()
    await expect(page.get_by_text("Pago registrado", exact=True)).to_be_visible()
    assert pagos[0]["monto"] == ["139.65"] and "cargos_incidencia_ids" not in pagos[0]
    await expect(page.get_by_label("Canal o Banco de Pago")).to_have_value("")
    await expect(page.get_by_label("Número de Operación Bancaria",exact=False)).to_have_value("")
    await expect(page.get_by_label("Fecha de Operación",exact=False)).to_have_value("")
    await expect(page.locator('input[type="file"]')).to_have_value("")
    await expect(page.get_by_role("checkbox",name="Cuota de mantenimiento 2026-11",exact=False)).to_be_disabled()
    await page.get_by_role("radio",name="Pagar en línea",exact=False).check()
    await expect(page.get_by_role("button",name="Continuar al pago")).to_be_disabled()
    await page.get_by_role("radio",name="Reportar pago",exact=False).check()
    await page.get_by_label("Destino del comprobante").select_option("INCIDENCIAS")
    await page.get_by_role("radio", name="Pago completo", exact=True).check()
    await expect(page.get_by_text("Total seleccionado: S/ 35.01", exact=True)).to_be_visible()
    await page.get_by_label("Canal o Banco de Pago").select_option("YAPE")
    await page.get_by_label("Número de Operación Bancaria", exact=False).fill("1234567")
    assert not await page.get_by_label("Número de Operación Bancaria", exact=False).evaluate("e => e.checkValidity()")
    await page.get_by_label("Número de Operación Bancaria", exact=False).fill("00123456")
    await page.get_by_label("Fecha de Operación",exact=False).fill("2026-11-25")
    await page.locator('input[type="file"]').set_input_files(
        {"name": "pago2.png", "mimeType": "image/png", "buffer": b"voucher interceptado"}
    )
    await page.get_by_role("button", name="Reportar Pago", exact=True).click()
    await page.get_by_role("button", name="Confirmar y enviar", exact=True).click()
    await expect(page.get_by_text("Pago registrado", exact=True)).to_be_visible()
    assert pagos[1]["monto"] == ["35.01"] and pagos[1]["cargos_incidencia_ids"] == ["cargo-1"]

    # La pasarela genera la plantilla sin upload; reintentar conserva operación y destinos.
    await page.get_by_role("radio", name="Pagar en línea", exact=False).check()
    await expect(page.locator('input[type="file"]')).to_have_count(0)
    await page.get_by_label("Destino del comprobante").select_option("RESERVAS")
    await page.get_by_role("radio", name="Pago completo", exact=True).check()
    await page.get_by_role("button",name="Continuar al pago").click()
    modal=page.get_by_role("dialog",name="Pagar en línea",exact=True)
    await modal.get_by_label("Canal o Banco de Pago").select_option("PLIN")
    await expect(
        modal.get_by_role("img", name="Solicitud de pago por Plin")
    ).to_be_visible()
    await expect(page.get_by_text("Total seleccionado: S/ 50.00", exact=True)).to_be_visible()
    for intento in range(2):
        await modal.get_by_role("button", name="Confirmar pago", exact=True).click()
        await expect(
            page.get_by_text(
                "No pudimos registrar tu comprobante" if intento == 0 else "Pago registrado",
                exact=True,
            )
        ).to_be_visible()
    assert simulaciones[0] == simulaciones[1]
    assert claves[0] == claves[1]
    assert simulaciones[0]["reserva_ids"] == ["reserva-1", "reserva-2"]
    assert "numero_operacion" not in simulaciones[0]
    assert simulaciones[0]["banco"] == "PLIN" and simulaciones[0]["monto"] == "50.00"
    assert "archivo_voucher" not in simulaciones[0]
    await expect(page.get_by_role("dialog",name="Pago registrado")).to_contain_text("00123456")
    await page.get_by_role("button",name="Entendido",exact=True).click()
    await expect(page.get_by_role("checkbox",name="Reserva de Parrilla 1",exact=False)).to_be_disabled()
    assert "simulado" not in (await page.locator("body").inner_text()).lower()
    estado["fallo_cobertura"]=True
    await page.get_by_role("button",name="Actualizar deuda",exact=True).click()
    await expect(page.get_by_text("No pudimos verificar los pagos en revisión. Actualiza antes de pagar.",exact=True)).to_be_visible()
    await expect(page.get_by_role("button",name="Continuar al pago")).to_be_disabled()
    estado["fallo_cobertura"]=False
    await page.get_by_role("button",name="Reintentar",exact=True).click()
    await page.get_by_role("radio", name="Reportar pago", exact=False).check()
    await expect(page.locator('input[type="file"]')).to_have_count(1)
    await page.get_by_label("Destino del comprobante").select_option("CUOTAS")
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
    await expect(
        page.get_by_text("No tienes obligaciones pendientes pagables en este grupo.", exact=True)
    ).to_be_visible()
    await page.evaluate("window.__liberarCuotas()")
    await page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )
    await expect(
        page.get_by_role("checkbox", name="Cuota de mantenimiento 2026-11", exact=False)
    ).to_have_count(0)
    await expect(page.get_by_role("button", name="Reportar Pago", exact=True)).to_be_disabled()
    await page.get_by_label("Departamento:", exact=True).select_option(A)

    await navegar("Reservas")
    espacio=page.get_by_label("Espacio Común",exact=False)
    fecha=page.get_by_label("Fecha de Reserva",exact=False)
    inicio=page.get_by_label("Hora Inicio",exact=False)
    fin=page.get_by_label("Hora Fin",exact=False)
    await expect(espacio).to_have_value("")
    await espacio.select_option(CID)
    await fecha.fill("2027-01-15")
    await inicio.fill("14:00")
    await fin.fill("16:00")
    await page.get_by_role("button",name="Confirmar Reserva",exact=True).click()
    await expect(page.get_by_text("Horario ocupado de prueba",exact=True)).to_be_visible()
    await expect(espacio).to_have_value(CID)
    await expect(fecha).to_have_value("2027-01-15")
    await expect(inicio).to_have_value("14:00")
    await page.get_by_role("button",name="Confirmar Reserva",exact=True).click()
    await expect(page.get_by_text("Reserva realizada",exact=True)).to_be_visible()
    for campo in (espacio,fecha,inicio,fin):
        await expect(campo).to_have_value("")
    await expect(page.get_by_role("button",name="Confirmar Reserva",exact=True)).to_be_disabled()

    await navegar("Incidencias")
    await expect(page.get_by_text("Reportado para todo el condominio", exact=True)).to_be_visible()
    await page.get_by_role("button", name="Reportar incidencia", exact=True).click()
    ubicacion = page.get_by_label("Ubicación automática")
    await expect(ubicacion).to_have_value("Torre de prueba · Piso 1 · Dpto 102")
    assert await ubicacion.get_attribute("readonly") is not None
    await page.get_by_label("Categoría", exact=False).select_option("Iluminación")
    await expect(
        page.get_by_text("Posible duplicado: ya existe un reporte abierto", exact=True)
    ).to_be_visible()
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
    await expect(
        page.get_by_text(
            "No hay reportes abiertos compartidos en tu torre o condominio.", exact=True
        )
    ).to_be_visible()
    await page.get_by_role("button", name="Reportar incidencia", exact=True).click()
    await page.get_by_label("Categoría", exact=False).select_option("Iluminación")
    await page.get_by_label("Descripción", exact=False).fill("Incidencia posterior")
    await page.get_by_label("Urgencia", exact=False).select_option("MEDIA")
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    await expect(
        page.get_by_role("checkbox", name="Confirmo que deseo reportar de todas formas")
    ).to_be_visible()
    await expect(page.get_by_label("Descripción", exact=False)).to_have_value(
        "Incidencia posterior"
    )
    await page.get_by_role("checkbox", name="Confirmo que deseo reportar de todas formas").check()
    await page.get_by_role("button", name="Enviar reporte", exact=True).click()
    await expect(page.get_by_text("Incidencia registrada", exact=True)).to_be_visible()
    assert len(reportes) == 3 and reportes[-1]["confirmar_duplicado"] == ["true"]
    assert not errores, errores
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
        "Desborde horizontal"
    )
    print(
        f"OK Chromium {width}px: dos métodos, tres destinos, plantilla, reintento idempotente, unidad e incidencias."
    )
    await page.close()


async def main(url):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        await escenario(browser, url, 1440, fallo=True)
        await escenario(browser, url, 390)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"))
