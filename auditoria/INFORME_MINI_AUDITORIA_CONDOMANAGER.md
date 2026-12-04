# Informe de Mini Auditoría: Seguridad y Performance — CondoManager

## 1. Datos generales y alcance

| Campo | Valor |
| :--- | :--- |
| **Aplicación** | CondoManager |
| **Commit auditado** | `9ede3d0` (rama `chore/auditoria-ejercicio4`) |
| **Fecha de ejecución** | _Por completar_ |
| **Integrantes** | _Integrante 1 / Integrante 2_ |
| **Entorno** | Local aislado con `docker-compose.auditoria.yml` (PostgreSQL 16 + Redis 7 + FastAPI + Next.js) |
| **Endpoint de lectura auditado** | `GET /api/v1/condominios/3fa85f64-5717-4562-b3fc-2c963f66afa6/areas?limit=50&offset=0` |
| **Formulario auditado** | `/login` -> `POST /api/v1/auth/login` |

### Limitaciones del alcance
- La auditoría se realizó en un entorno local con datos ficticios (`seed_usuarios_demo` y `seed_areas_demo`).
- La pasarela de pagos en el proyecto es simulada y quedó fuera del alcance de las pruebas dinámicas.
- Las pruebas de rendimiento reflejan una instancia local en Docker y comparan dos niveles de carga (10 y 50 VUs).

---

## 2. Inventario tecnológico y versiones

**Fecha de recopilación:** 2026-12-04 (UTC). Entorno construido con
`docker-compose.auditoria.yml`, proyecto `condomanager-auditoria`; sus cuatro
contenedores estaban `healthy` durante la captura. El código y los manifiestos
auditados son idénticos a `9ede3d0` en las rutas verificadas, aunque el HEAD de
trabajo es `67a7f55` (preparación del entorno). La comparación está registrada en
`auditoria/evidencias/diferencias_codigo_base.txt`.

| Componente | Versión exacta | Fuente de verificación |
| :--- | :--- | :--- |
| Python | `3.12.16` | Intérprete del contenedor backend; imagen base declarada `python:3.12-slim` |
| FastAPI / Uvicorn | `0.165.0` / `0.54.0` | Paquetes instalados en el backend |
| Pydantic / pydantic-settings | `2.14.4` / `2.16.3` | Paquetes instalados en el backend |
| SQLAlchemy / Alembic / asyncpg | `2.1.9` / `1.20.1` / `0.32.0` | Paquetes instalados en el backend |
| Cliente Redis (Python) / APScheduler | `8.2.0` / `3.11.3` | Paquetes instalados en el backend |
| PyJWT / python-jose | `2.15.1` / `3.5.0` | Paquetes instalados en el backend |
| Node.js / npm | `22.23.5` / `10.9.9` | Contenedor frontend; imagen base declarada `node:22-alpine` |
| Next.js / React / React DOM | `14.2.35` / `18.3.1` / `18.3.1` | Paquetes disponibles en el frontend standalone |
| TypeScript / Tailwind CSS | `5.9.3` / `3.4.19` | Versiones resueltas de build en `frontend/package-lock.json` |
| PostCSS / Autoprefixer / ESLint | `8.5.28` / `10.6.1` / `8.57.1` | Versiones resueltas de build en `frontend/package-lock.json` |
| PostgreSQL | `16.15` | Binario del contenedor `postgres:16-alpine` |
| Redis (servidor) | `7.4.11` | Binario del contenedor `redis:7-alpine` |
| Docker cliente / servidor | `29.10.1` / `29.10.1` | `docker version` del host |
| Docker Compose | `5.8.1` | `docker compose version` del host |
| Semgrep | `1.187.0` | `semgrep --version` en `semgrep/semgrep:latest` |
| CodeQL | Acción `github/codeql-action@v4`; lenguajes `python` y `javascript-typescript` | Workflow `.github/workflows/codeql.yml`; no se obtuvo la versión exacta del motor/CLI remoto |
| OWASP ZAP / Grafana k6 | Imágenes declaradas `ghcr.io/zaproxy/zaproxy:stable` / `grafana/k6` | README; versiones instaladas pendientes de la ejecución DAST/performance |

**Evidencias del inventario:** `auditoria/evidencias/inventario_versiones.json`
consolida versiones, identificadores/digests de imágenes y SHA-256 de los
manifiestos. `pip_freeze_backend.txt` contiene el inventario completo instalado;
`versiones_backend.txt`, `versiones_frontend.txt`, `python_backend.txt`,
`version_npm.txt`, `version_postgresql.txt`, `version_redis.txt`,
`versiones_docker.txt`, `version_compose.txt`, `versiones_herramientas.txt` y
`estado_contenedores.txt` conservan los comandos y sus salidas en esa carpeta.

Las dependencias de Python se declaran mediante rangos; las versiones anteriores
son las instaladas en esta construcción, no versiones históricas del commit.
TypeScript, Tailwind y las demás herramientas de build se identificaron desde el
lockfile, no como paquetes presentes en el contenedor standalone final. Las
etiquetas Docker son mutables: para identificar esta ejecución se conservan los
digests observados.

---

## 3. Análisis Estático (SAST)

### 3.1. Verificación de CodeQL

Se consultaron el 2026-12-04 los check runs públicos del commit completo
`9ede3d0840e130d4dfabf0a813c66df38c62ee6d`. La ejecución
[47001619503](https://github.com/NikoTS04/CondoManager/actions/runs/47001619503)
terminó el 2026-12-03 con estos resultados:

| Lenguaje | Job | Estado | Anotaciones del check |
| :--- | :--- | :--- | :---: |
| Python | [143895523896](https://github.com/NikoTS04/CondoManager/actions/runs/47001619503/job/143895523896) | `completed / success` | 0 |
| JavaScript / TypeScript | [143895524329](https://github.com/NikoTS04/CondoManager/actions/runs/47001619503/job/143895524329) | `completed / success` | 0 |

La ejecución previa `46997394314` sobre el mismo SHA también terminó con éxito
y 0 anotaciones en ambos lenguajes. Los registros y las respuestas vacías de
anotaciones se conservan en `auditoria/evidencias/codeql_checkruns_9ede3d0.json`
y `codeql_anotaciones_*.json`; el resumen está en
`auditoria/sast/codeql_verificacion.json`.

**Límite de la verificación:** 0 anotaciones no equivale a 0 alertas de Code
scanning. La consulta del endpoint de alertas de `main` devolvió **HTTP 401** sin
credenciales (`auditoria/evidencias/codeql_acceso_alertas.json`); no se obtuvo
el listado autenticado ni un SARIF de CodeQL. Por ello, el conteo de alertas de
CodeQL queda **no verificable**, y no permite demostrar la condición de menos de
3 alertas. Se ejecutó el respaldo Semgrep por autorización expresa, dejando
registrada esta limitación. Para cerrar la evidencia de CodeQL se requiere
exportar Security → Code scanning o su API autenticada y comprobar el SHA analizado.

### 3.2. Ejecución local de Semgrep

**Herramienta ejecutada:** Semgrep Community `1.187.0`, el 2026-12-04 (UTC).

**Alcance solicitado:** `src/` y `frontend/src/`, sin diferencias de código
respecto al commit base en esas rutas.

**Reglas solicitadas:** `p/python`, `p/typescript` y `p/owasp-top-ten`, resueltas
desde el Registry durante esta ejecución.

Comando del README, adaptado únicamente a la sintaxis Bash:

```bash
docker run --rm -v "${PWD}:/src" semgrep/semgrep semgrep scan \
  --config p/python --config p/typescript --config p/owasp-top-ten \
  --json --output /src/auditoria/sast/semgrep_report.json \
  /src/src /src/frontend/src
```

| Métrica observada | Resultado |
| :--- | :--- |
| Código de salida | `0` |
| Hallazgos (`results`) | **0** |
| Errores (`errors`) | **0** |
| Archivos analizados | **276** (172 `.py`, 89 `.tsx`, 14 `.ts` y 1 `.css` en el listado JSON de rutas) |
| Reglas cargadas / aplicadas | **567 / 231** según consola; no todas aplican a los lenguajes/archivos encontrados |
| Líneas parseadas | Aproximadamente **100 %** de los archivos analizados, según consola |
| Archivos omitidos por patrones `.semgrepignore` | **144**, según consola |

**Evidencia primaria:** `auditoria/sast/semgrep_report.json` (JSON original).

**Resumen verificable:** `auditoria/sast/semgrep_resumen.json` (incluye SHA-256
del reporte).

**Salida de ejecución:** `auditoria/evidencias/semgrep_console.txt`.

### 3.3. Ejecución ampliada y reglas propias

Ante el resultado inicial, se autorizó una segunda ejecución el **2026-12-04,
15:51:36–15:51:51 UTC**, con Semgrep `1.187.0`. La línea base anterior se conserva
íntegra: `semgrep_report.json` mantiene el SHA-256
`5a1a36d546901cb31f41306db02698af544b2d3842938a359b663320590f14ac`.

Se validaron los packs públicos `p/security-audit`, `p/secrets`, `p/default`,
`p/python`, `p/typescript`, `p/react`, `p/nextjs` y `p/ci` (**1122 reglas**),
además de **9 reglas propias** en
`auditoria/sast/rules/condomanager-custom.yml`. Estas últimas buscan patrones de
configuración, almacenamiento de tokens, exportación CSV, propagación de
excepciones y referencias CI para revisión manual; no prueban por sí solas una
vulnerabilidad. Se distinguen mediante `metadata.origin=custom-condomanager` y
sus límites están descritos en `auditoria/sast/rules/README.md`.

**Alcance ampliado:** `src/`, `frontend/src/`, `scripts/`, `migrations/`,
`alembic.ini`, los dos Dockerfiles, `docker-compose*.yml` y `.github/workflows/`.
Se excluyeron explícitamente `.env*`, `**/.env*`, `auditoria/**`,
`**/node_modules/**` y `**/.next/**`. Los fixtures sintéticos de las reglas no
forman parte de los targets. El código/infra general comparado permanece igual
a `9ede3d0`; el Compose aislado fue añadido en `67a7f55`
(`auditoria/evidencias/diferencias_alcance_ampliado.txt`).

Reproducción desde la raíz:

```bash
python3 auditoria/evidencias/ejecutar_sast_ampliado.py
python3 auditoria/evidencias/verificar_sast_ampliado.py
```

El primer script registra el comando completo, fechas, versión, digest de la
imagen y hash de las reglas propias. Los packs públicos se resuelven desde el
Registry y pueden cambiar en una nueva ejecución.

| Métrica | Resultado de la ejecución ampliada |
| :--- | :--- |
| Configuración / pruebas propias | 0 errores de configuración; **9/9** tests de reglas aprobados con casos positivos y negativos |
| Reglas cargadas / aplicadas | **1131 / 539** |
| Archivos analizados | **350** |
| Código de salida / errores JSON | **0 / 0** |
| Coincidencias totales | **170**, también 170 claves únicas regla/ruta/línea |
| Origen de las coincidencias | **86 públicas / 84 propias** |
| Severidad asignada por Semgrep | **26 ERROR / 130 WARNING / 14 INFO** |
| Omisiones por patrones `.semgrepignore` | **144**, según consola |

**170 coincidencias no equivalen a 170 vulnerabilidades.** Hay reglas
superpuestas y falsos positivos; por ejemplo, las 50 referencias mutables de
Actions son señaladas por una regla pública y otra propia. Se seleccionaron los
cuatro riesgos distintos siguientes, sin contar las repeticiones como problemas
independientes. Las alertas SQL restantes requieren triaje individual.

**Evidencias:** `auditoria/sast/semgrep_expanded_report.json` (original),
`semgrep_expanded_resumen.json` (conteos, comandos y hashes),
`hallazgos_seleccionados.json` (en esa misma carpeta),
`auditoria/evidencias/semgrep_expanded_console.txt`, validaciones
`semgrep_expanded_*_validation.txt` y `semgrep_custom_tests.txt`.

### 3.4. Hallazgos seleccionados y clasificación contextual

| # | Hallazgo y categoría | Severidad | Archivo y línea | ¿Falso positivo? | Impacto y remediación recomendada |
| :--- | :--- | :--- | :--- | :--- | :--- |
| SAST-01 | Fórmulas sin neutralizar en CSV; CWE-1236 / A03:2021. Regla propia `condomanager-review-csv-formulas`. | **Media** | `frontend/src/features/junta/EstructuraCondominio.tsx:45`; flujo de exportación en 337–348 | **No**, tras revisión y reproducción local. Los esquemas permiten `=1+1` y el codificador lo conserva; la regla sola es heurística. | Un gestor puede introducir una fórmula que otra persona interprete al abrir el CSV. Neutralizar prefijos de fórmula/control antes del escape CSV y probar con el programa consumidor. No se demostró ejecución de código. |
| SAST-02 | Token Bearer persistente en `localStorage`; CWE-922 / A07:2021. Regla propia `condomanager-token-localstorage`. | **Media** | `frontend/src/context/AuthContext.tsx:114–115` | **No como debilidad de almacenamiento**; no se ha demostrado un XSS. | Si un script malicioso ejecuta en el mismo origen, puede leer token y perfil. Valorar BFF/cookie `HttpOnly`, `Secure`, `SameSite` y control CSRF; minimizar persistencia. La expiración, revocación y revalidación existentes limitan el riesgo. |
| SAST-03 | Contraseña root MinIO con fallback conocido y puertos publicados; CWE-1392 / A05:2021. Regla propia `condomanager-minio-password-fallback`. | **Media, condicionada** | `docker-compose.yml:25`, publicaciones en 27–28 | **No para la configuración versionada**; el servicio no está en el Compose aislado de auditoría. | Si se inicia el Compose general sin sobrescribir la contraseña y el servicio es accesible, permite usar un default administrativo conocido. Exigir la variable con `${MINIO_ROOT_PASSWORD:?…}` y restringir la exposición a loopback/red privada. |
| SAST-04 | GitHub Actions con tags mutables; CWE-829 / A08:2021. Regla pública `github-actions-mutable-action-tag`, corroborada por regla propia. | **Media, cadena de suministro** | `.github/workflows/cd.yml:40`; ejemplo representativo de 50 referencias | **No como debilidad de integridad**; no se detectó compromiso del proveedor. | Un cambio/compromiso del tag puede alterar código ejecutado con acceso al token del job (`packages: write`). Fijar SHA completo verificado y automatizar actualizaciones revisadas; mantener permisos mínimos. |

El triaje completo de estos cuatro hallazgos, sus precondiciones, mitigaciones
presentes, falsos positivos revisados y candidatos pendientes está en
`auditoria/evidencias/triaje_hallazgos.md`. La reproducción CSV no destructiva
está en `csv_formula_reproduccion.txt`: usa el codificador real extraído del
archivo y los esquemas reales, sin escribir en base de datos ni ejecutar una
hoja de cálculo.

### 3.5. Interpretación y límites

La ampliación identificó **cuatro debilidades/riesgos verificables**, tres
mediante reglas propias y uno mediante una regla pública corroborada. No se
afirma que sean cuatro explotaciones productivas demostradas. La severidad del
informe es contextual; `ERROR` de Semgrep no equivale automáticamente a Alta.

Se descartaron, entre otros, alertas XXE que solo importan `escape` para escapar
texto, una consulta SQL con UUID constante y una importación dinámica desde una
lista literal de migraciones. Las alertas restantes no revisadas no se consideran
vulnerabilidades confirmadas. El aumento de resultados proviene del cambio de
reglas/alcance, no de introducir fallos en el código.

El comando original conserva su resultado de **0 hallazgos**. CodeQL mantiene
su límite de acceso autenticado. Ambos escaneos respetan las exclusiones y se
limitan a archivos versionados; no sustituyen una auditoría de dependencias,
revisión exhaustiva de autorización/lógica de negocio ni DAST. El control de
secretos locales comprueba únicamente ausencia de copias en los entregables;
no diagnostica el almacenamiento legítimo de secretos mediante `.env` como una
vulnerabilidad por sí mismo.

---

## 4. Análisis Dinámico (DAST — OWASP ZAP)

**Objetivo escaneado:** `/login` (`http://localhost:3000/login`) y API (`http://localhost:8000`)  
**Evidencia:** `auditoria/dast/zap_frontend_login.html`, `auditoria/dast/zap_backend_api.html`

| # | Alerta ZAP | Riesgo ZAP | Categoría OWASP Top 10 (2021) | ¿Falso positivo? | Justificación y remediación |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | _Por completar_ | _Alto / Medio / Bajo / Info_ | _Ej. A05:2021 Security Misconfiguration_ | _Sí / No_ | _Por completar_ |
| 2 | _Por completar_ | _Alto / Medio / Bajo / Info_ | _Ej. A03:2021 / A07:2021 ..._ | _Sí / No_ | _Por completar_ |

---

## 5. Pruebas de Performance (k6)

**Endpoint:** `GET /api/v1/condominios/3fa85f64-5717-4562-b3fc-2c963f66afa6/areas?limit=50&offset=0` (autenticado con rol `AUDITOR`)  
**Script:** `auditoria/performance/k6_areas_comunes.js`  
**Umbrales definidos:** `p95 < 500 ms` y `tasa de errores < 1 %`

| Métrica | Prueba 1 (10 VUs / 30 s) | Prueba 2 (50 VUs / 30 s) | Umbral | Cumple |
| :--- | :---: | :---: | :---: | :---: |
| Solicitudes totales | _-_ | _-_ | - | - |
| Throughput (req/s) | _-_ | _-_ | - | - |
| Latencia promedio (ms) | _-_ | _-_ | - | - |
| Latencia mínima / máxima (ms) | _-_ | _-_ | - | - |
| **Latencia p95 (ms)** | _-_ | _-_ | `< 500 ms` | _Sí / No_ |
| **Tasa de errores (%)** | _-_ | _-_ | `< 1 %` | _Sí / No_ |

### Análisis de degradación (10 VUs -> 50 VUs)
- _Describir dónde se observa la degradación (aumento de p95, saturación de CPU en Uvicorn/worker único, pool de conexiones PostgreSQL o errores HTTP) respaldado por los resúmenes JSON y `docker stats`._

---

## 6. Clasificación priorizada y recomendaciones justificadas

| Prioridad | Origen | Hallazgo / Cuello de botella | Acción recomendada | Justificación técnica |
| :---: | :--- | :--- | :--- | :--- |
| **P1** | _SAST / DAST / k6_ | _Por completar_ | _Por completar_ | _Por completar_ |
| **P2** | _SAST / DAST / k6_ | _Por completar_ | _Por completar_ | _Por completar_ |
| **P3** | _SAST / DAST / k6_ | _Por completar_ | _Por completar_ | _Por completar_ |

---

## 7. Índice de evidencias

- `auditoria/sast/` — _listar archivos_
- `auditoria/dast/` — _listar archivos_
- `auditoria/performance/` — _listar archivos_
- `auditoria/evidencias/` — _listar capturas_
