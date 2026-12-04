"""Ejecuta el SAST ampliado sin cambiar la línea base ni escanear .env*.

Uso desde la raíz: python3 auditoria/evidencias/ejecutar_sast_ampliado.py
Las reglas públicas del Registry pueden cambiar. El script registra el digest
de la imagen, los hashes de reglas locales, fechas y comandos de esta ejecución.
"""

import hashlib
import json
import re
import shlex
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCIAS = ROOT / "auditoria/evidencias"
SAST = ROOT / "auditoria/sast"
PACKS = ["p/security-audit", "p/secrets", "p/default", "p/python", "p/typescript",
         "p/react", "p/nextjs", "p/ci"]
REGLAS = "auditoria/sast/rules/condomanager-custom.yml"
EXCLUSIONES = [".env*", "**/.env*", "auditoria/**", "**/node_modules/**", "**/.next/**"]


def sha256(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def guardar_json(ruta, datos):
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n")


def ejecutar(comando, nombre):
    inicio = datetime.now(UTC).isoformat()
    with (EVIDENCIAS / nombre).open("w") as salida:
        salida.write(f"Fecha UTC: {inicio}\nComando: {shlex.join(comando)}\n\n")
        salida.flush()
        resultado = subprocess.run(comando, cwd=ROOT, stdout=salida, stderr=subprocess.STDOUT, check=False)
        salida.write(f"\nCódigo de salida: {resultado.returncode}\n")
    if resultado.returncode != 0:
        raise RuntimeError(f"Falló {nombre}: código {resultado.returncode}")
    return {"inicio_utc": inicio, "fin_utc": datetime.now(UTC).isoformat(),
            "comando": shlex.join(comando), "codigo_salida": resultado.returncode}


def main():
    base = SAST / "semgrep_report.json"
    hash_base = sha256(base)
    targets = ["src", "frontend/src", "scripts", "migrations", "alembic.ini", "Dockerfile",
               "frontend/Dockerfile", ".github/workflows"]
    targets += sorted(str(p.relative_to(ROOT)) for p in ROOT.glob("docker-compose*.yml"))
    docker = ["docker", "run", "--rm", "-v", f"{ROOT}:/src", "-w", "/src",
              "semgrep/semgrep", "semgrep", "scan"]
    configs = [argumento for pack in PACKS for argumento in ["--config", pack]]
    validacion = ejecutar(docker + ["--validate"] + configs, "semgrep_expanded_public_validation.txt")
    assert "Configuration is valid" in (EVIDENCIAS / "semgrep_expanded_public_validation.txt").read_text()
    ejecutar(docker + ["--validate", "--config", REGLAS], "semgrep_expanded_custom_validation.txt")
    assert "Configuration is valid" in (EVIDENCIAS / "semgrep_expanded_custom_validation.txt").read_text()
    pruebas = ejecutar(docker + ["--test", "--config", "/src/auditoria/sast/rules",
                                "/src/auditoria/sast/fixtures"], "semgrep_custom_tests.txt")
    assert "All tests passed" in (EVIDENCIAS / "semgrep_custom_tests.txt").read_text()
    excludes = [argumento for patron in EXCLUSIONES for argumento in ["--exclude", patron]]
    comando = docker + configs + ["--config", REGLAS] + excludes + [
        "--json", "--output", "/src/auditoria/sast/semgrep_expanded_report.json",
    ] + targets
    ejecucion = ejecutar(comando, "semgrep_expanded_console.txt")
    reporte_path = SAST / "semgrep_expanded_report.json"
    reporte = json.loads(reporte_path.read_text())
    assert not reporte["errors"], "Consultar errores reales del reporte antes de entregar"
    assert sha256(base) == hash_base, "La línea base debe permanecer intacta"
    rutas = reporte["paths"]["scanned"]
    assert all(not Path(p).name.startswith(".env") for p in rutas)
    assert all(not p.removeprefix("/src/").startswith("auditoria/") for p in rutas)
    custom = [r for r in reporte["results"] if r["extra"].get("metadata", {}).get("origin") == "custom-condomanager"]
    consola = (EVIDENCIAS / "semgrep_expanded_console.txt").read_text()
    aplicadas = re.search(r"Rules run:\s*(\d+)", consola)
    omitidas = re.search(r"Files matching .semgrepignore patterns:\s*(\d+)", consola)
    imagen = json.loads(subprocess.check_output([
        "docker", "image", "inspect", "--format",
        '{"Id":{{json .Id}},"RepoDigests":{{json .RepoDigests}}}', "semgrep/semgrep",
    ], text=True))
    guardar_json(SAST / "semgrep_expanded_resumen.json", {
        "version": reporte["version"], "ejecucion": ejecucion,
        "validacion_publica": validacion, "pruebas_reglas": pruebas,
        "packs_publicos": PACKS, "reglas_propias": REGLAS,
        "sha256_reglas_propias": sha256(ROOT / REGLAS),
        "imagen_semgrep": imagen, "targets": targets, "exclusiones": EXCLUSIONES,
        "sha256_reporte": sha256(reporte_path), "sha256_linea_base_conservada": hash_base,
        "hallazgos": len(reporte["results"]),
        "hallazgos_reglas_propias": len(custom),
        "hallazgos_reglas_publicas": len(reporte["results"]) - len(custom),
        "coincidencias_unicas_regla_ruta_linea": len({
            (r["check_id"], r["path"], r["start"]["line"]) for r in reporte["results"]
        }),
        "por_severidad_semgrep": dict(Counter(r["extra"]["severity"] for r in reporte["results"])),
        "por_regla": dict(Counter(r["check_id"] for r in reporte["results"])),
        "errores": reporte["errors"], "archivos_analizados": len(rutas),
        "por_extension": dict(Counter(Path(p).suffix for p in rutas)),
        "reglas_aplicadas_segun_consola": int(aplicadas[1]) if aplicadas else None,
        "omisiones_semgrepignore_segun_consola": int(omitidas[1]) if omitidas else None,
    })
    print(f"Semgrep ampliado: {len(reporte['results'])} coincidencias; {len(custom)} de reglas propias; "
          f"{len(rutas)} archivos; {len(reporte['errors'])} errores.")


if __name__ == "__main__":
    main()
