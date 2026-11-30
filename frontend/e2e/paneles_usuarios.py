"""Regresión Chromium: cinco filas, scroll interno y selección sin UUID visible.

Con Next iniciado: python frontend/e2e/paneles_usuarios.py http://127.0.0.1:3077
La API se intercepta; test_candidatos_usuarios_db comprueba los alcances en SQL.
"""

import asyncio
import json
import sys
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from con77_aislamiento import PERFIL, A
from playwright.async_api import async_playwright, expect


async def verificar(url):
    personas = [
        {
            "id": str(UUID(int=i)), "nombre": "Persona", "apellido": f"{i:02}",
            "email": f"p{i}@ejemplo.test", "rol": "RESIDENTE", "rol_activo": True,
            "documento_identidad": str(i), "esta_activo": True, "es_superadmin": False,
            "unidades": [{"edificio_nombre": "Torre B", "departamento_id": str(UUID(int=500+i)),
                          "numero": str(100+i), "tipo_relacion": "INQUILINO"}],
        } for i in range(1, 61)
    ]
    externa = dict(personas[-1], id=str(UUID(int=90)), nombre="Cuenta", apellido="Externa", unidades=[])
    pagos = [{"id": str(UUID(int=i)), "banco": "Banco", "numero_operacion": str(i),
              "monto": "30.00", "estado": "EN_REVISION", "fecha_operacion": "2026-11-15"}
             for i in range(1, 21)]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={"width": 1440, "height": 960})
        await page.add_init_script(
            "localStorage.setItem('condo_token','test');"
            f"localStorage.setItem('condo_user', JSON.stringify({json.dumps(PERFIL)}));"
        )

        async def responder(route):
            url = urlsplit(route.request.url)
            params = parse_qs(url.query)
            path = url.path
            if path.endswith("/auth/me"):
                data = PERFIL
            elif path.endswith("/condominios"):
                data = [{"id": A, "nombre": "Condominio A"}]
            elif path.endswith("/usuarios/candidatos"):
                lista = personas + ([externa] if params["uso"] == ["ASIGNACION"] else [])
                q = params.get("q", [""])[0]
                encontrados = [p for p in lista if q in f"{p['nombre']} {p['apellido']}"]
                inicio = int(params["offset"][0])
                data = encontrados[inicio:inicio + int(params["limit"][0])]
            elif path.endswith("/usuarios"):
                data = personas[:50]
            elif path.endswith("/pagos/comprobantes"):
                data = pagos
            else:
                data = []
            await route.fulfill(json=data)

        await page.route("**/api/v1/**", responder)
        await page.goto(url + "/junta")
        nav = page.get_by_role("navigation", name="Secciones de Junta")

        async def recorrer(nombre, cantidad):
            panel = page.get_by_role("region", name=nombre)
            filas = panel.locator("tbody > tr")
            await expect(filas).to_have_count(cantidad)
            await panel.hover()
            assert await panel.evaluate("""p => {
                const filas = p.querySelectorAll('tbody > tr'), fin = p.getBoundingClientRect().top + p.clientHeight;
                return filas[4].getBoundingClientRect().bottom <= fin + 1 && filas[5].getBoundingClientRect().top >= fin - 1;
            }"""), f"{nombre}: inicialmente deben verse cinco filas"
            pagina_y = await page.evaluate("scrollY")
            await page.mouse.wheel(0, 20000)
            await expect(filas.last).to_be_in_viewport()
            assert await page.evaluate("scrollY") == pagina_y

        await nav.get_by_role("button", name="Usuarios", exact=True).click()
        await recorrer("Usuarios del condominio", 50)
        await page.get_by_label("Buscar: Usuario saliente").fill("Persona 60")
        saliente = page.get_by_role("combobox", name="Usuario saliente", exact=True)
        await saliente.select_option(label="Persona 60 · Torre B · Dpto. 160 · p60@ejemplo.test")
        await expect(page.get_by_label("Unidad del inquilino").locator("option").last).to_have_text("Torre B · Dpto. 160")
        await page.get_by_label("Buscar: Usuario existente").fill("Externa")
        existente = page.get_by_role("combobox", name="Usuario existente", exact=True)
        await existente.select_option(label="Cuenta Externa · Sin unidad asignada · p60@ejemplo.test")
        await expect(page.get_by_role("button", name="Asignar rol", exact=True)).to_be_enabled()
        await nav.get_by_role("button", name="Conciliación", exact=True).click()
        await recorrer("Comprobantes de la bandeja", 20)
        await browser.close()
        print("OK: scroll interno hasta la última fila y selección contextual/global por nombre.")


if __name__ == "__main__":
    asyncio.run(verificar(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3077"))
