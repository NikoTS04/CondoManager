"""Cuotas reales y emisión única en Chromium, con API interceptada (sin escrituras)."""

import asyncio
import json
import sys
from urllib.parse import parse_qs, urlsplit

from con77_aislamiento import PERFIL, A, P
from playwright.async_api import async_playwright, expect

D = "11111111-1111-4111-8111-111111111111"
E = "22222222-2222-4222-8222-222222222222"


async def escenario(browser, url, caso, width=1440):
    page = await browser.new_page(viewport={"width": width, "height": 1000})
    page.set_default_timeout(15000)
    estado = {"emitido": caso in ("EMITIDO", "PERIODO"), "posts": 0}
    pendientes = []
    errores = []
    page.on("pageerror", lambda error: errores.append(str(error)))
    await page.add_init_script(
        "localStorage.setItem('condo_token','test-cuotas');"
        f"localStorage.setItem('condo_user',JSON.stringify({json.dumps(PERFIL)}));"
        f"localStorage.setItem('condo_active_id','{A}');"
    )

    async def responder(route):
        parsed = urlsplit(route.request.url)
        path = parsed.path
        if path.endswith("/auth/me"):
            data = PERFIL
        elif path.endswith("/condominios"):
            data = [{"id": A, "nombre": "Condominio A"}]
        elif path.endswith("/cuotas/por-periodo"):
            if caso == "ERROR":
                await route.fulfill(status=503, json={"mensaje": "Consulta no disponible"})
                return
            periodo_consultado = parse_qs(parsed.query)["periodo"][0]
            data = {"condominio_id": A, "periodo": periodo_consultado, "moneda": "PEN",
                    "emitido": estado["emitido"], "lote_id": P if estado["emitido"] else None,
                    "fecha_emision": "2026-12-01T15:30:51Z" if estado["emitido"] else None,
                    "total_cuotas": 1 if estado["emitido"] else 0,
                    "cuotas": [{"cuota_id": P, "departamento_id": D, "departamento_numero": "101",
                                "edificio_id": E, "edificio_nombre": "Torre piloto", "coeficiente": "0.6800",
                                "monto_total_exigible": "139.65", "monto_pagado": "20.00",
                                "monto_pendiente": "119.65", "estado": "PAGO_PARCIAL"}] if estado["emitido"] else []}
            if caso == "PERIODO":
                if periodo_consultado != "2027-01":
                    pendientes.append((route, data))
                    return
                data["cuotas"][0]["monto_total_exigible"] = "175.68"
        elif path.endswith("/cuotas/emitir-lote"):
            estado["posts"] += 1
            estado["emitido"] = True
            if caso == "CONFLICTO":
                await route.fulfill(status=409, json={"error_code": "LOTE_YA_EMITIDO", "mensaje": "El periodo ya tiene un lote persistido."})
            else:
                await route.fulfill(status=201, json={"total_cuotas_emitidas": 1})
            return
        elif path.endswith("/departamentos"):
            data = [{"id": D, "edificio_id": E, "numero": "101", "piso": 1, "activo": True,
                     "coeficiente_participacion": "0.6800", "saldo_a_favor": "0.00", "estado_financiero": "AL_DIA"}]
        elif path.endswith("/edificios"):
            data = [{"id": E, "condominio_id": A, "nombre_bloque": "Torre piloto", "total_pisos": 14}]
        elif "/condominios/" in path and "/presupuestos/" in path:
            periodo = path.rsplit("/", 1)[1]
            data = {"id": P, "condominio_id": A, "periodo": periodo, "moneda": "PEN", "monto_total": "20360.00",
                    "fecha_vencimiento": periodo + "-10", "estado": "APROBADO", "version": 4, "items": [],
                    "aprobado_por": "Junta", "aprobado_en": "2026-12-01T15:30:20Z"}
        elif path.endswith("/prorrateo"):
            data = {"version": 4, "estado": "APROBADO", "monto_total": "20360.00", "cuotas": {D: "139.65"}, "items": [], "edificios": []}
        else:
            data = []
        await route.fulfill(json=data)

    await page.route("**/api/v1/**", responder)
    await page.goto(url + "/junta")
    nav = page.get_by_role("navigation", name="Secciones de Junta")
    if caso != "EMITIDO":
        await nav.get_by_role("button", name="Presupuesto", exact=True).click()
        await expect(page.get_by_text("Presupuesto aprobado cargado.", exact=True)).to_be_visible()
    if caso == "PERIODO":
        await page.locator('input[type="month"]').fill("2027-01")
        await expect(page.get_by_text("Presupuesto aprobado cargado.", exact=True)).to_be_visible()
    await nav.get_by_role("button", name="Distribución y emisión", exact=True).click()
    emitir = page.get_by_role("button", name="Emitir cuotas", exact=True)
    if caso == "PERIODO":
        panel = page.get_by_role("region", name="Cuotas emitidas")
        await expect(panel).to_contain_text("175.68")
        assert pendientes
        for route, data in pendientes:
            await route.fulfill(json=data)
        await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        await expect(panel).to_contain_text("175.68")
        await expect(panel).not_to_contain_text("139.65")
        await expect(emitir).to_have_count(0)
        assert estado["posts"] == 0
    elif caso == "ERROR":
        await expect(page.get_by_text("No se pudo verificar el periodo", exact=True)).to_be_visible()
        await expect(emitir).to_be_disabled()
        assert estado["posts"] == 0
    else:
        if caso != "EMITIDO":
            await expect(page.get_by_role("region", name="Prorrateo aprobado")).to_contain_text("139.65")
            await expect(emitir).to_be_enabled()
            await emitir.click()
            if caso == "CONCURRENTE":
                estado["emitido"] = True
            await page.get_by_role("dialog").get_by_role("button", name="Emitir cuotas", exact=True).click()
        await expect(page.get_by_role("region", name="Cuotas emitidas")).to_contain_text("139.65")
        await expect(page.get_by_role("region", name="Cuotas emitidas")).to_contain_text("119.65")
        await expect(emitir).to_have_count(0)
        await expect(page.get_by_text("No se pudo emitir:", exact=False)).to_have_count(0)
        assert estado["posts"] == (0 if caso in ("EMITIDO", "CONCURRENTE") else 1)
        if caso == "CONFLICTO":
            await expect(page.get_by_text("ya fueron emitidas. Se actualizó la consulta.", exact=False)).to_be_visible()
        asistente = page.get_by_role("list", name="Asistente de presupuesto y emisión")
        await expect(asistente).to_contain_text("Cuotas emitidas")
    assert not errores, errores
    await page.close()
    print(f"OK Chromium: {caso}, {width}px")


async def verificar(url):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            for caso in ("EMITIDO", "EXITO", "CONFLICTO", "CONCURRENTE", "ERROR", "PERIODO"):
                await escenario(browser, url, caso)
            await escenario(browser, url, "EMITIDO", width=390)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(verificar(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"))
