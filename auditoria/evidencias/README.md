# Evidencias de inventario y SAST — Secciones 2 y 3

Captura: **2026-12-04 UTC**. Commit base:
`9ede3d0840e130d4dfabf0a813c66df38c62ee6d`; HEAD de trabajo: `67a7f55`.
Los resultados se explican en las secciones 2 y 3 de
[`../INFORME_MINI_AUDITORIA_CONDOMANAGER.md`](../INFORME_MINI_AUDITORIA_CONDOMANAGER.md).

## Inventario

| Archivo | Contenido |
| :--- | :--- |
| `inventario_versiones.json` | Consolidado de versiones reales, versiones de build del lockfile, SHA-256 de manifiestos e identificadores/digests de imágenes |
| `pip_freeze_backend.txt` | Inventario completo de paquetes Python instalados |
| `python_backend.txt`, `versiones_backend.txt` | Versión del intérprete y paquetes principales del backend |
| `versiones_frontend.txt`, `version_npm.txt` | Node.js, npm, Next.js, React y React DOM del contenedor final |
| `version_postgresql.txt`, `version_redis.txt` | Versiones de los binarios de base de datos y caché |
| `versiones_docker.txt`, `version_compose.txt` | Docker cliente/servidor y Docker Compose del host |
| `versiones_herramientas.txt` | Versión ejecutada de Semgrep |
| `estado_contenedores.txt` | Estado saludable, imágenes y puertos de los cuatro contenedores |
| `commit_trabajo.txt`, `diferencias_codigo_base.txt` | SHA de trabajo y comparación con la base; la salida vacía después de la cabecera del diff acredita igualdad en las rutas consultadas |
| `validacion_entrega.txt` | Validación de JSON, hash del reporte, coherencia de conteos, SHA base, manifiestos y alcance de los cambios del informe |

## CodeQL

| Archivo | Contenido |
| :--- | :--- |
| `codeql_checkruns_9ede3d0.json` | Respuesta pública completa de check runs para el SHA base |
| `codeql_anotaciones_143895523896.json`, `codeql_anotaciones_143895524329.json` | Respuestas de anotaciones de Python y JavaScript/TypeScript, ejecución `47001619503` |
| `codeql_anotaciones_143881994050.json`, `codeql_anotaciones_143881993819.json` | Respuestas de la ejecución previa `46997394314` sobre el mismo SHA |
| `codeql_acceso_alertas.json` | HTTP 401 al consultar alertas sin credenciales; registra un límite de acceso, no un conteo de alertas |
| `../sast/codeql_verificacion.json` | Resumen de estados, URLs, SHA y limitación de acceso |

La consulta pública se guardó mediante la biblioteca estándar de Python. Se
intentó utilizar GitHub CLI `2.83.2`, pero no había sesión autenticada disponible.
**Los checks exitosos y las anotaciones vacías no acreditan cero alertas CodeQL.**

## Semgrep

| Archivo | Contenido |
| :--- | :--- |
| `semgrep_console.txt` | Salida original de consola: 231 reglas aplicadas, 276 archivos, 144 omisiones y 0 hallazgos |
| `../sast/semgrep_report.json` | Reporte original: `results: []`, `errors: []`, versión y rutas analizadas |
| `../sast/semgrep_resumen.json` | Resumen calculado del reporte y la consola, con hash SHA-256 |

El comando exacto del README se ejecutó con Semgrep `1.187.0` y finalizó con
código 0 y 0 hallazgos. Ese resultado original se conserva. El conteo CodeQL
sigue pendiente de una consulta autenticada o exportación verificable de Security.

## SAST ampliado y triaje

Segunda ejecución autorizada: **170 coincidencias (86 públicas / 84 propias)**,
350 archivos, 539 reglas aplicadas y 0 errores. Se documentaron **cuatro riesgos
contextuales distintos**, incluyendo una regla pública corroborada por una propia.
La reproducción CSV conserva `=1+1` al exportar y confirma que los esquemas lo
aceptan; no evalúa fórmulas ni escribe en base de datos. El resto se contrasta
estáticamente. Los conteos de alertas incluyen duplicados y falsos positivos.

| Archivo | Contenido |
| :--- | :--- |
| `../sast/semgrep_expanded_report.json` | Reporte original de la ampliación |
| `../sast/semgrep_expanded_resumen.json` | Comando, fechas, digest, hashes, origen y conteos |
| `../sast/hallazgos_seleccionados.json` | Cuatro hallazgos respaldados por regla/ruta/línea, severidad contextual y precondiciones |
| `../sast/rules/condomanager-custom.yml`, `../sast/rules/README.md` | Nueve reglas propias y sus límites |
| `../sast/fixtures/condomanager-custom.py`, `../sast/fixtures/condomanager-custom.tsx` | Casos sintéticos positivos/negativos de reglas, excluidos del escaneo real |
| `semgrep_expanded_public_validation.txt`, `semgrep_expanded_custom_validation.txt` | Validación de 1122 reglas públicas y nueve propias |
| `semgrep_custom_tests.txt` | 9/9 tests de reglas aprobados |
| `semgrep_expanded_console.txt` | Salida completa del escaneo, con comando y código de salida |
| `triaje_hallazgos.md` | Análisis de los cuatro riesgos, condiciones, mitigaciones, remediaciones, falsos positivos y pendientes |
| `csv_formula_reproduccion.txt` | Reproducción local inocua con código y esquemas reales |
| `diferencias_alcance_ampliado.txt` | Comparación del código/infra general del nuevo alcance con el commit base |
| `validacion_sast_ampliado.txt`, `validacion_entrega.txt` | Consistencia de JSON/hashes, línea base conservada, Ruff, tests, alcance del informe y control booleano de secretos locales |
| `ejecutar_sast_ampliado.py`, `verificar_sast_ampliado.py` | Scripts de reproducción del escaneo y verificación |

Las exclusiones explícitas `.env*`, `**/.env*`, `auditoria/**`,
`**/node_modules/**` y `**/.next/**` evitan incluir secretos locales, evidencias y
fixtures en los targets. El verificador consulta valores sensibles de archivos
locales exclusivamente en memoria para comprobar que no se copiaron; solo guarda
el resultado booleano. La existencia de `.env` por sí sola no es un hallazgo.

## Reproducción

Con `.env.auditoria.local` ya creado según el README general:

```bash
docker compose -p condomanager-auditoria --env-file .env.auditoria.local \
  -f docker-compose.auditoria.yml up -d --build

docker run --rm -v "${PWD}:/src" semgrep/semgrep semgrep scan \
  --config p/python --config p/typescript --config p/owasp-top-ten \
  --json --output /src/auditoria/sast/semgrep_report.json \
  /src/src /src/frontend/src > auditoria/evidencias/semgrep_console.txt 2>&1

python3 auditoria/evidencias/recolectar_evidencias.py
```

El script vuelve a capturar y **sobrescribe** estas evidencias; las versiones,
imágenes y reglas remotas pueden variar en una nueva ejecución. El resumen de
Semgrep conserva el hash del reporte al que corresponde. Las salidas son
evidencias textuales/JSON, no capturas de pantalla ni exportaciones SARIF.

Para reproducir únicamente la ampliación, conservando el reporte original:

```bash
python3 auditoria/evidencias/ejecutar_sast_ampliado.py
python3 auditoria/evidencias/verificar_sast_ampliado.py
```

Estos scripts sobrescriben los entregables de la ampliación y la validación
consolidada. Requieren Docker y los contenedores backend/frontend para la prueba
CSV y Ruff. Los packs remotos y etiquetas Docker pueden cambiar: el resumen
registra la versión/digest y los hashes observados, no promete resultados futuros
idénticos ni fija una cantidad mínima artificial de vulnerabilidades.

El entorno queda levantado para continuar DAST y k6. La preparación de datos
ficticios corresponde al Paso 3 del README general; no es necesaria para este
análisis estático. `.env.auditoria.local` permanece ignorado por Git y no forma
parte de estas evidencias.
