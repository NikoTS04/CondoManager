"""Dashboard en Chromium contra build real y API interceptada, sin tocar Supabase.

Ejecutar: uv run --no-project --with playwright python frontend/e2e/dashboard_resumen.py URL
"""

import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from con77_aislamiento import PERFIL, A
from playwright.async_api import async_playwright, expect


def resumen(periodo):
    return {
        "indicadores": {
            "periodo": periodo,
            "moneda": "PEN",
            "generado_en": "2026-12-02T12:00:00Z",
            "fecha_corte": periodo + "-28",
            "fecha_deuda": "2026-12-02",
            "morosidad_porcentaje": "12.50",
            "deuda_vencida": "125.00",
            "ingresos": "1234.56",
            "egresos": "200.00",
            "flujo_neto": "1034.56",
            "saldo_caja": "500.00",
            "fondo_moras_disponible": "20.00",
            "fondo_reserva": "80.00",
            "fondo_reserva_motivo": "Reserva manual demostrativa",
        },
        "comprobantes_pendientes": 31,
        "comprobantes_observados": 2,
        "unidades_activas": 139,
        "unidades_inactivas": 1,
        "unidades_deudoras": 8,
        "presupuesto": {"estado": "APROBADO", "monto_total": "2000.00", "moneda": "PEN"},
        "cuotas_emitidas": 139,
        "ultimo_cierre": {"periodo": "2025-01", "estado": "CERRADO", "publicado_en": None},
    }


async def caso(browser, url, rol, ancho):
    page = await browser.new_page(viewport={"width": ancho, "height": 1000})
    perfil = {**PERFIL, "rol": rol, "condominio_id": A, "condominio_nombre": "Condominio de prueba"}
    await page.add_init_script(
        f"localStorage.setItem('condo_user',JSON.stringify({json.dumps(perfil)}));"
        f"localStorage.setItem('condo_active_id','{A}');localStorage.setItem('condo_token','dashboard');"
    )
    errores, solicitudes, escrituras = [], [], []
    estado = {"fallar": False}
    page.on("pageerror", lambda e: errores.append(str(e)))

    async def responder(route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path
        if request.method not in ("GET", "OPTIONS"):
            escrituras.append(path)
        if path.endswith("/auth/me"):
            data = perfil
        elif path.endswith("/condominios"):
            data = [{"id": A, "nombre": "Condominio de prueba"}]
        elif path.endswith("/reportes/resumen"):
            periodo = parse_qs(parsed.query)["periodo"][0]
            solicitudes.append(periodo)
            if estado["fallar"]:
                estado["fallar"] = False
                await route.fulfill(
                    status=503, json={"mensaje": "Resumen temporalmente no disponible"}
                )
                return
            data = resumen(periodo)
        elif path.endswith("/pagos/comprobantes"):
            # La bandeja falla; Resumen no debe depender de ella.
            await route.fulfill(status=503, json={"mensaje": "Bandeja no disponible"})
            return
        elif path.endswith("/cuotas/por-periodo"):
            data = {
                "condominio_id": A,
                "periodo": parse_qs(parsed.query).get("periodo", ["2025-01"])[0],
                "emitido": False,
                "cuotas": [],
                "total_cuotas": 0,
            }
        elif "/condominios/" in path and "/presupuestos/" in path:
            await route.fulfill(
                status=404,
                json={"error_code": "PRESUPUESTO_NO_ENCONTRADO", "mensaje": "Sin presupuesto"},
            )
            return
        else:
            data = []
        await route.fulfill(json=data)

    await page.route("**/api/v1/**", responder)
    await page.goto(url + "/junta")
    await expect(page.get_by_text("Recaudación del periodo", exact=True)).to_be_visible()
    await expect(page.get_by_text("S/ 1,234.56", exact=True)).to_be_visible()
    await expect(page.get_by_text("31", exact=True)).to_be_visible()
    await expect(page.get_by_text("Presupuesto aprobado", exact=True)).to_be_visible()
    await page.get_by_label("Periodo financiero").fill("2025-01")
    await expect(
        page.get_by_role("heading", name="Situación financiera · 2025-01", exact=True)
    ).to_be_visible()
    estado["fallar"] = True
    await page.get_by_role("button", name="Actualizar resumen", exact=True).click()
    await expect(page.get_by_text("Resumen no disponible", exact=True)).to_be_visible()
    await expect(page.get_by_text("S/ 1,234.56", exact=True)).to_have_count(0)
    await page.get_by_role("button", name="Reintentar", exact=True).click()
    await expect(page.get_by_text("S/ 1,234.56", exact=True)).to_be_visible()
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    Path("/tmp/opencode").mkdir(exist_ok=True)
    await page.screenshot(path=f"/tmp/opencode/dashboard-{rol}-{ancho}.png", full_page=True)
    await page.get_by_role("button", name="Ver presupuesto y emisión", exact=True).click()
    await expect(page.get_by_label("Periodo")).to_have_value("2025-01")
    assert "2025-01" in solicitudes
    assert not escrituras, escrituras
    assert not errores, errores
    await page.close()


async def main(url):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for rol in ("ADMIN_JUNTA", "AUDITOR", "SUPERADMIN"):
            for ancho in (1440, 390):
                await caso(browser, url, rol, ancho)
                print(f"OK {rol} {ancho}px")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3100"))
