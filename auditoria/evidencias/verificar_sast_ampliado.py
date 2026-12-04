"""Contrasta los hallazgos seleccionados y genera evidencia local no destructiva.

Uso: python3 auditoria/evidencias/verificar_sast_ampliado.py
Lee secretos locales únicamente en memoria para detectar copias accidentales;
no muestra valores ni escribe su contenido en los archivos de auditoría.
"""

import ast
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SAST = ROOT / "auditoria/sast"
EV = ROOT / "auditoria/evidencias"
HALLAZGOS = [
    {"id": "SAST-01", "titulo": "Fórmulas sin neutralizar en exportación CSV",
     "regla": "condomanager-review-csv-formulas",
     "ruta": "frontend/src/features/junta/EstructuraCondominio.tsx", "linea": 45,
     "cwe": "CWE-1236", "owasp_2021": "A03", "severidad_contextual": "Media",
     "condicion": "Un usuario con permiso de gestión introduce una fórmula; otra persona abre el CSV en una hoja de cálculo.",
     "validacion": "Heurística custom confirmada leyendo el flujo y reproduciendo =1+1 sin abrir una hoja de cálculo."},
    {"id": "SAST-02", "titulo": "Token de sesión persistente accesible desde JavaScript",
     "regla": "condomanager-token-localstorage",
     "ruta": "frontend/src/context/AuthContext.tsx", "linea": 114,
     "cwe": "CWE-922", "owasp_2021": "A07", "severidad_contextual": "Media",
     "condicion": "Requiere ejecución de JavaScript no confiable en el mismo origen, por ejemplo por XSS; no se confirmó un vector XSS.",
     "validacion": "Persistencia comprobada en el código; expiración, revocación y revalidación limitan el riesgo."},
    {"id": "SAST-03", "titulo": "Fallback de contraseña root MinIO con puertos publicados",
     "regla": "condomanager-minio-password-fallback", "ruta": "docker-compose.yml", "linea": 25,
     "cwe": "CWE-1392", "owasp_2021": "A05", "severidad_contextual": "Media",
     "condicion": "Ejecutar el Compose general sin MINIO_ROOT_PASSWORD y permitir acceso de red a 9000/9001.",
     "validacion": "Configuración literal y publicaciones sin IP loopback comprobadas; MinIO no forma parte del Compose aislado auditado."},
    {"id": "SAST-04", "titulo": "GitHub Actions con referencias mutables",
     "regla": "yaml.github-actions.security.github-actions-mutable-action-tag.github-actions-mutable-action-tag",
     "ruta": ".github/workflows/cd.yml", "linea": 40,
     "cwe": "CWE-829", "owasp_2021": "A08", "severidad_contextual": "Media",
     "condicion": "Cambio malicioso o compromiso de un tag de un proveedor de Actions; no se ha confirmado compromiso alguno.",
     "validacion": "Regla pública corroborada por regla custom; docker/login-action usa un tag y recibe GITHUB_TOKEN en un job con packages: write."},
]


def guardar_json(ruta, datos):
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n")


def evidencia_csv():
    fuente = (ROOT / "frontend/src/features/junta/EstructuraCondominio.tsx").read_text()
    codigo = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const fuente = fs.readFileSync(0, 'utf8');
const fragmento = fuente.match(/const texto = String\(valor\);[\s\S]*?: texto;/);
if (!fragmento) throw new Error('No se encontró el codificador real: revisar el código');
const codificar = vm.runInNewContext('(valor) => { ' + fragmento[0] + ' }');
const formula = '=1+1';
const resultado = codificar(formula);
if (resultado !== formula) throw new Error('La fórmula ya no se conserva como se esperaba');
console.log(JSON.stringify({origen:'codificador extraído del archivo real',entrada:formula,
  celda_exportada:resultado,formula_conservada:resultado.startsWith('='),
  limite:'No se ejecutó Excel/LibreOffice ni se evaluó la fórmula'},null,2));
"""
    resultado = subprocess.run([
        "docker", "exec", "-i", "condomanager-audit-frontend", "node", "-e", codigo,
    ], input=fuente, text=True, capture_output=True, check=True)
    esquema = subprocess.run([
        "docker", "exec", "condomanager-audit-backend", "python", "-c",
        ("import json; from src.modules.condominios.estructura.schemas import "
        "CrearEdificioRequest,CrearDepartamentoRequest; "
        "e=CrearEdificioRequest(nombre_bloque='=1+1',total_pisos=1); "
        "d=CrearDepartamentoRequest(numero='=1+1',piso=1,coeficiente_participacion='1.0000'); "
        "print(json.dumps({'nombre_aceptado':e.nombre_bloque,'numero_aceptado':d.numero,"
        "'limite':'Validación de esquemas, sin escritura en base de datos'},ensure_ascii=False,indent=2))"),
    ], text=True, capture_output=True, check=True)
    (EV / "csv_formula_reproduccion.txt").write_text(
        f"Fecha UTC: {datetime.now(UTC).isoformat()}\n"
        "Prueba local con =1+1; sin red externa ni cambios en base de datos.\n\n"
        + resultado.stdout + "\nValidación de los esquemas reales:\n" + esquema.stdout
    )


def sin_secretos_locales():
    secretos = set()
    # Solo se consultan claves sensibles; los valores no se imprimen ni se guardan.
    for ruta in ROOT.glob(".env*"):
        if not ruta.is_file() or ruta.name.endswith(".example"):
            continue
        for linea in ruta.read_text().splitlines():
            if "=" not in linea or linea.lstrip().startswith("#"):
                continue
            clave, valor = linea.split("=", 1)
            valor = valor.strip().strip('"\x27')
            if not re.search(r"PASSWORD|SECRET|TOKEN|KEY|DATABASE_URL", clave, re.IGNORECASE):
                continue
            if len(valor) >= 8 and "${" not in valor:
                secretos.update([valor, unquote(valor)])
                if "://" in valor:
                    password = urlsplit(valor).password
                    if password and len(unquote(password)) >= 8:
                        secretos.update([password, unquote(password)])
    for ruta in (ROOT / "auditoria").rglob("*"):
        if ruta.is_file() and ruta.suffix in {".json", ".txt", ".md", ".py", ".yml", ".tsx"}:
            contenido = ruta.read_text()
            if any(valor in contenido for valor in secretos):
                return False
    return True


def main():
    original = SAST / "semgrep_report.json"
    reporte = json.loads((SAST / "semgrep_expanded_report.json").read_text())
    resumen = json.loads((SAST / "semgrep_expanded_resumen.json").read_text())
    assert json.loads(original.read_text())["results"] == []
    assert hashlib.sha256(original.read_bytes()).hexdigest() == resumen["sha256_linea_base_conservada"]
    assert hashlib.sha256((SAST / "semgrep_expanded_report.json").read_bytes()).hexdigest() == resumen["sha256_reporte"]
    assert hashlib.sha256((ROOT / resumen["reglas_propias"]).read_bytes()).hexdigest() == resumen["sha256_reglas_propias"]
    seleccionados = []
    for item in HALLAZGOS:
        coincidencias = [r for r in reporte["results"] if r["check_id"].endswith(item["regla"])
                         and r["path"] == item["ruta"] and r["start"]["line"] == item["linea"]]
        assert len(coincidencias) == 1, f"Hallazgo sin respaldo único: {item['id']}"
        alerta = coincidencias[0]
        assert 0 < item["linea"] <= len((ROOT / item["ruta"]).read_text().splitlines())
        seleccionados.append(item | {
            "check_id": alerta["check_id"], "severidad_semgrep": alerta["extra"]["severity"],
            "origen": "custom" if alerta["extra"].get("metadata", {}).get("origin") == "custom-condomanager" else "publico",
            "es_falso_positivo": False,
            "naturaleza": "debilidad o riesgo contextual; no explotación productiva demostrada",
        })
    guardar_json(SAST / "hallazgos_seleccionados.json", seleccionados)
    evidencia_csv()
    assert sin_secretos_locales(), "Control booleano de secretos locales: False; revisar evidencias antes de entregar"
    errores = reporte["errors"]
    assert not errores
    assert resumen["hallazgos"] == len(reporte["results"])
    assert resumen["hallazgos_reglas_publicas"] + resumen["hallazgos_reglas_propias"] == len(reporte["results"])
    assert len(reporte["paths"]["scanned"]) == resumen["archivos_analizados"]
    comparadas = [p for p in resumen["targets"] if p != "docker-compose.auditoria.yml"]
    comando_diff = ["git", "diff", "9ede3d0", "--", *comparadas]
    diff = subprocess.check_output(comando_diff, cwd=ROOT, text=True)
    (EV / "diferencias_alcance_ampliado.txt").write_text(
        "Comando: " + " ".join(comando_diff) + "\n\n" + diff
    )
    assert not diff, "El código ampliado difiere de la base: revisar atribución del análisis"
    for ruta in [*SAST.glob("*.json"), *EV.glob("*.json")]:
        json.loads(ruta.read_text())
    for nombre in ["ejecutar_sast_ampliado.py", "verificar_sast_ampliado.py", "recolectar_evidencias.py"]:
        fuente = (EV / nombre).read_text()
        ast.parse(fuente)
        subprocess.run([
            "docker", "exec", "-i", "condomanager-audit-backend", "ruff", "check",
            "--stdin-filename", "auditoria/evidencias/" + nombre,
        ], input=fuente, text=True, capture_output=True, check=True)
    pruebas = (EV / "semgrep_custom_tests.txt").read_text()
    assert "9/9:" in pruebas and "All tests passed" in pruebas
    informe = ROOT / "auditoria/INFORME_MINI_AUDITORIA_CONDOMANAGER.md"
    previo = subprocess.check_output(["git", "show", "HEAD:auditoria/INFORME_MINI_AUDITORIA_CONDOMANAGER.md"], cwd=ROOT, text=True)
    assert previo.split("## 2.")[0] == informe.read_text().split("## 2.")[0]
    assert previo.split("## 4.", 1)[1] == informe.read_text().split("## 4.", 1)[1]
    subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
    (EV / "validacion_sast_ampliado.txt").write_text(
        f"Fecha UTC: {datetime.now(UTC).isoformat()}\n"
        f"JSON, hashes de reporte, reglas y línea base: correctos\n"
        f"Coincidencias: {len(reporte['results'])}; archivos: {len(reporte['paths']['scanned'])}; errores: {len(errores)}\n"
        f"Hallazgos seleccionados respaldados por regla/ruta/línea: {len(seleccionados)}\n"
        "Reproducción CSV local: fórmula conservada; esquemas aceptan =1+1; sin cambios en base de datos\n"
        "Control booleano: ausencia de valores sensibles de .env* locales en evidencias: True\n"
        "Sintaxis Python y Ruff de los tres scripts: correctos; tests Semgrep: 9/9\n"
        "Alcance de cambios del informe: secciones 2 y 3; git diff --check: correcto\n"
        "Código/infra general del alcance ampliado: sin diferencias frente a 9ede3d0; Compose de auditoría añadido en 67a7f55\n"
    )
    inventario = json.loads((EV / "inventario_versiones.json").read_text())
    assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h
               for p, h in inventario["sha256_manifiestos"].items())
    (EV / "validacion_entrega.txt").write_text(
        f"Fecha UTC: {datetime.now(UTC).isoformat()}\n"
        "Inventario: hashes de manifiestos verificados\n"
        "Línea base Semgrep: 0 hallazgos; reporte original intacto\n"
        f"Ampliación: {len(reporte['results'])} coincidencias; {len(seleccionados)} riesgos contextuales seleccionados\n"
        "Verificación ampliada, reproducción CSV, Ruff y tests de reglas: correctos\n"
        "Detalle: validacion_sast_ampliado.txt\n"
        "CodeQL: conteo autenticado de alertas sigue pendiente; las anotaciones no lo sustituyen\n"
    )
    print("Validación ampliada correcta: 4 hallazgos respaldados y control de secretos superado.")


if __name__ == "__main__":
    main()
