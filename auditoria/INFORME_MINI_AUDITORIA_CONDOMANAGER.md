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

- **Frontend:** Next.js `14.2.35`, React `18`, TypeScript, Tailwind CSS (Node 22 Alpine en contenedor).
- **Backend:** Python `3.12`, FastAPI, SQLAlchemy asíncrono, Pydantic, Alembic.
- **Base de datos y caché:** PostgreSQL `16-alpine` (volumen local), Redis `7-alpine`.
- **Herramientas de auditoría:**
  - SAST: CodeQL (GitHub Actions) / Semgrep (si aplica).
  - DAST: OWASP ZAP Baseline (`ghcr.io/zaproxy/zaproxy:stable`).
  - Performance: Grafana k6 (`grafana/k6`).

> _Completar versiones exactas instaladas en el contenedor backend (`docker exec condomanager-audit-backend pip freeze`) si es necesario._

---

## 3. Análisis Estático (SAST)

**Herramienta ejecutada:** _CodeQL / Semgrep_  
**Evidencia:** `auditoria/sast/...`

| # | Hallazgo | Severidad | Archivo y línea | ¿Falso positivo? | Impacto y remediación recomendada |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | _Por completar_ | _Alta / Media / Baja_ | `ruta:linea` | _Sí / No (justificar)_ | _Por completar_ |
| 2 | _Por completar_ | _Alta / Media / Baja_ | `ruta:linea` | _Sí / No (justificar)_ | _Por completar_ |
| 3 | _Por completar_ | _Alta / Media / Baja_ | `ruta:linea` | _Sí / No (justificar)_ | _Por completar_ |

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
