"""Captura reproducible del inventario y evidencia pública de CodeQL.

Ejecutar desde la raíz: python3 auditoria/evidencias/recolectar_evidencias.py
Requiere los cuatro contenedores de auditoría activos y el reporte Semgrep.
Sobrescribe únicamente los archivos de evidencia generados por este script.
No captura variables de entorno ni credenciales de los contenedores.
"""

import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCIAS = ROOT / "auditoria/evidencias"
SAST = ROOT / "auditoria/sast"
FECHA = datetime.now(UTC).isoformat()
BASE = "9ede3d0840e130d4dfabf0a813c66df38c62ee6d"


def guardar_json(path, contenido):
    path.write_text(json.dumps(contenido, indent=2, ensure_ascii=False) + "\n")


def ejecutar(nombre, comando):
    resultado = subprocess.run(
        comando, cwd=ROOT, text=True, capture_output=True, check=True
    )
    (EVIDENCIAS / nombre).write_text(
        f"Fecha UTC: {FECHA}\nComando: {subprocess.list2cmdline(comando)}\n\n"
        + resultado.stdout
        + resultado.stderr
    )
    return resultado.stdout.strip()


def api_github(ruta):
    url = "https://api.github.com/repos/NikoTS04/CondoManager/" + ruta
    peticion = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "CondoManager-auditoria"}
    )
    try:
        with urllib.request.urlopen(peticion, timeout=60) as respuesta:
            return {"url": url, "http_status": respuesta.status, "body": json.load(respuesta)}
    except urllib.error.HTTPError as error:
        return {"url": url, "http_status": error.code, "body": json.load(error)}


def inventario():
    datos = {"fecha_utc": FECHA, "commit_base": BASE}
    datos["head"] = ejecutar("commit_trabajo.txt", ["git", "rev-parse", "HEAD"])
    ejecutar(
        "diferencias_codigo_base.txt",
        ["git", "diff", BASE, "--", "src", "frontend/src", "requirements.txt",
         "frontend/package.json", "frontend/package-lock.json", "Dockerfile", "frontend/Dockerfile"],
    )
    datos["docker"] = ejecutar(
        "versiones_docker.txt", ["docker", "version", "--format", "{{.Client.Version}} / {{.Server.Version}}"]
    )
    datos["compose"] = ejecutar("version_compose.txt", ["docker", "compose", "version"])
    ejecutar("estado_contenedores.txt", [
        "docker", "ps", "--filter", "name=condomanager-audit", "--format",
        "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}",
    ])
    datos["python"] = ejecutar("python_backend.txt", [
        "docker", "exec", "condomanager-audit-backend", "python", "--version",
    ])
    ejecutar("pip_freeze_backend.txt", [
        "docker", "exec", "condomanager-audit-backend", "python", "-m", "pip", "freeze",
    ])
    paquetes = ["fastapi", "uvicorn", "pydantic", "pydantic-settings", "SQLAlchemy",
                "alembic", "asyncpg", "redis", "APScheduler", "PyJWT", "python-jose"]
    datos["backend"] = json.loads(ejecutar("versiones_backend.txt", [
        "docker", "exec", "condomanager-audit-backend", "python", "-c",
        "import json,importlib.metadata as m; print(json.dumps({p:m.version(p) for p in "
        + repr(paquetes) + "},indent=2))",
    ]))
    datos["frontend_runtime"] = json.loads(ejecutar("versiones_frontend.txt", [
        "docker", "exec", "condomanager-audit-frontend", "node", "-e",
        ("console.log(JSON.stringify({node:process.version,next:require('next/package.json').version,"
         "react:require('react/package.json').version,react_dom:require('react-dom/package.json').version},null,2))"),
    ]))
    datos["npm"] = ejecutar("version_npm.txt", [
        "docker", "exec", "condomanager-audit-frontend", "npm", "--version",
    ])
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text())
    datos["frontend_lockfile_build"] = {
        paquete: lock["packages"]["node_modules/" + paquete]["version"]
        for paquete in ["typescript", "tailwindcss", "postcss", "autoprefixer", "eslint"]
    }
    datos["postgresql"] = ejecutar("version_postgresql.txt", [
        "docker", "exec", "condomanager-audit-postgres", "postgres", "--version",
    ])
    datos["redis"] = ejecutar("version_redis.txt", [
        "docker", "exec", "condomanager-audit-redis", "redis-server", "--version",
    ])
    datos["semgrep"] = ejecutar("versiones_herramientas.txt", [
        "docker", "run", "--rm", "semgrep/semgrep", "semgrep", "--version",
    ])
    imagenes = []
    for servicio in ["backend", "frontend", "postgres", "redis"]:
        imagen_id = subprocess.check_output([
            "docker", "inspect", "--format", "{{.Image}}", "condomanager-audit-" + servicio,
        ], text=True).strip()
        imagenes.append(json.loads(subprocess.check_output([
            "docker", "image", "inspect", "--format",
            '{"Id":{{json .Id}},"RepoTags":{{json .RepoTags}},"RepoDigests":{{json .RepoDigests}}}',
            imagen_id,
        ], text=True)))
    imagenes.append(json.loads(subprocess.check_output([
        "docker", "image", "inspect", "--format",
        '{"Id":{{json .Id}},"RepoTags":{{json .RepoTags}},"RepoDigests":{{json .RepoDigests}}}',
        "semgrep/semgrep",
    ], text=True)))
    datos["imagenes"] = imagenes
    datos["sha256_manifiestos"] = {
        nombre: hashlib.sha256((ROOT / nombre).read_bytes()).hexdigest()
        for nombre in ["requirements.txt", "frontend/package.json", "frontend/package-lock.json",
                       "Dockerfile", "frontend/Dockerfile", "docker-compose.auditoria.yml"]
    }
    guardar_json(EVIDENCIAS / "inventario_versiones.json", datos)


def codeql():
    checks = api_github(f"commits/{BASE}/check-runs?per_page=100")
    guardar_json(EVIDENCIAS / "codeql_checkruns_9ede3d0.json", checks)
    if checks["http_status"] != 200:
        raise RuntimeError("No se pudieron consultar los check runs públicos")
    resumen = {"fecha_utc": FECHA, "commit_base": BASE, "autenticacion": "sin credenciales",
               "check_runs": []}
    for check in checks["body"]["check_runs"]:
        if "CodeQL" not in check["name"]:
            continue
        anotaciones = api_github(f"check-runs/{check['id']}/annotations?per_page=100")
        guardar_json(EVIDENCIAS / f"codeql_anotaciones_{check['id']}.json", anotaciones)
        resumen["check_runs"].append({
            clave: check.get(clave)
            for clave in ["id", "name", "head_sha", "status", "conclusion", "html_url", "started_at", "completed_at"]
        } | {"annotations_count": check["output"]["annotations_count"]})
    alertas = api_github("code-scanning/alerts?ref=refs/heads/main&per_page=100")
    guardar_json(EVIDENCIAS / "codeql_acceso_alertas.json", alertas)
    resumen["http_alertas"] = alertas["http_status"]
    resumen["conteo_alertas_code_scanning"] = None
    resumen["interpretacion"] = (
        "Los check runs exitosos y sus anotaciones vacías no acreditan cero alertas de Code scanning. "
        "El conteo de alertas no pudo verificarse sin autenticación. "
        "Se ejecutó Semgrep como respaldo autorizado; no se afirma que CodeQL tenga cero alertas."
    )
    guardar_json(SAST / "codeql_verificacion.json", resumen)


def resumen_semgrep():
    ruta = SAST / "semgrep_report.json"
    reporte = json.loads(ruta.read_text())
    consola = (EVIDENCIAS / "semgrep_console.txt").read_text()
    reglas = re.search(r"Rules run:\s*(\d+)", consola)
    omitidos = re.search(r"Files matching .semgrepignore patterns:\s*(\d+)", consola)
    guardar_json(SAST / "semgrep_resumen.json", {
        "fecha_recopilacion_utc": FECHA,
        "fecha_modificacion_reporte_utc": datetime.fromtimestamp(
            ruta.stat().st_mtime, UTC
        ).isoformat(),
        "version": reporte["version"],
        "comando": 'docker run --rm -v "${PWD}:/src" semgrep/semgrep semgrep scan '
                   '--config p/python --config p/typescript --config p/owasp-top-ten '
                   '--json --output /src/auditoria/sast/semgrep_report.json /src/src /src/frontend/src',
        "hallazgos": len(reporte["results"]),
        "por_severidad": dict(Counter(r["extra"]["severity"] for r in reporte["results"])),
        "errores": reporte["errors"],
        "archivos_analizados": len(reporte["paths"]["scanned"]),
        "sha256_reporte": hashlib.sha256(ruta.read_bytes()).hexdigest(),
        "reglas_aplicadas_segun_consola": int(reglas[1]) if reglas else None,
        "archivos_omitidos_segun_consola": int(omitidos[1]) if omitidos else None,
    })


if __name__ == "__main__":
    inventario()
    codeql()
    resumen_semgrep()
    print("Inventario y evidencias de CodeQL/Semgrep guardados en auditoria/.")
