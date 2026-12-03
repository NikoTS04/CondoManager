# Mini Auditoría — Ejercicio 4 (CondoManager)

- **Rama de trabajo:** `chore/auditoria-ejercicio4`
- **Commit base auditado:** `9ede3d0` (`main`)
- **Endpoint de lectura seleccionado:** `GET /api/v1/condominios/3fa85f64-5717-4562-b3fc-2c963f66afa6/areas?limit=50&offset=0`
- **Formulario seleccionado:** `/login` (`POST /api/v1/auth/login`)

---

## Estructura de entregables

```text
auditoria/
├── README.md                                  # Esta guía de ejecución reproducible
├── INFORME_MINI_AUDITORIA_CONDOMANAGER.md     # Plantilla del informe final
├── sast/                                      # Reportes/exportaciones SAST (CodeQL y/o Semgrep)
├── dast/                                      # Reportes OWASP ZAP (HTML y JSON)
├── performance/                               # Script k6 y resúmenes JSON (10 VUs y 50 VUs)
└── evidencias/                                # Capturas de pantalla y logs de soporte
```

---

## Paso 1. Crear `.env.auditoria.local` (una sola vez por equipo)

Este archivo está ignorado por Git (`.env.*.local`). Genera secretos efímeros exclusivos para la auditoría local sin tocar `.env` ni Supabase:

### PowerShell (Windows)
```powershell
$dbPass = -join ((48..57 + 65..90 + 97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
$jwtSec = -join ((48..57 + 65..90 + 97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
@"
AUDIT_DB_PASSWORD=$dbPass
AUDIT_JWT_SECRET=$jwtSec
"@ | Set-Content -Encoding ascii .env.auditoria.local
```

### Bash (Linux / macOS / WSL)
```bash
cat <<EOF > .env.auditoria.local
AUDIT_DB_PASSWORD=$(openssl rand -hex 16)
AUDIT_JWT_SECRET=$(openssl rand -hex 32)
EOF
```

---

## Paso 2. Levantar el entorno aislado

Usa siempre `-p condomanager-auditoria --env-file .env.auditoria.local -f docker-compose.auditoria.yml`:

```powershell
docker compose -p condomanager-auditoria --env-file .env.auditoria.local -f docker-compose.auditoria.yml up -d --build
```

Verifica que los 4 servicios estén `healthy` / `running`:

```powershell
docker compose -p condomanager-auditoria --env-file .env.auditoria.local -f docker-compose.auditoria.yml ps
```

> El backend aplica `alembic upgrade head` automáticamente **solo** sobre la base local `condomanager_audit` (puerto `127.0.0.1:5433`, volumen `audit_postgres_data`).

---

## Paso 3. Cargar datos ficticios de prueba (seeds)

Ejecuta ambos scripts en orden dentro del contenedor del backend:

```powershell
docker exec condomanager-audit-backend python -m scripts.seed_usuarios_demo
docker exec condomanager-audit-backend python -m scripts.seed_areas_demo
```

Las cuentas demo ficticias creadas para pruebas locales se encuentran definidas en `src/modules/usuarios/demo.py` (para k6 se recomienda la cuenta de rol `AUDITOR`: `auditor@villabonita3.pe`).

---

## Paso 4. Verificar salud, login y endpoint de lectura

```powershell
# 1) Readiness del backend y disponibilidad del frontend
Invoke-RestMethod http://localhost:8000/api/v1/ready
(Invoke-WebRequest http://localhost:3000/login -UseBasicParsing).StatusCode

# 2) Autenticación con cuenta AUDITOR (consulta la clave demo en src/modules/usuarios/demo.py)
$body = @{
  email = "auditor@villabonita3.pe"
  password = "<CLAVE_DEMO_AUDITOR>"
  condominio_id = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
} | ConvertTo-Json

$login = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/auth/login" -ContentType "application/json" -Body $body
$TOKEN = $login.access_token

# 3) Probar endpoint de lectura seleccionado
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/condominios/3fa85f64-5717-4562-b3fc-2c963f66afa6/areas?limit=50&offset=0" -Headers @{ Authorization = "Bearer $TOKEN" }
```

---

## Paso 5. SAST (Integrante 1)

### Opción principal: CodeQL (GitHub Actions)
1. Revisa los resultados del workflow `.github/workflows/codeql.yml` en la pestaña **Security -> Code scanning** de GitHub sobre el commit auditado.
2. Exporta/captura las alertas en `auditoria/sast/` y `auditoria/evidencias/`.
3. Si CodeQL devuelve **3 o más alertas**, selecciona y clasifica **3 hallazgos** (severidad, archivo/línea, impacto, corrección y verdadero/falso positivo).

### Respaldo local con Semgrep (Docker) si CodeQL reporta menos de 3 hallazgos
```powershell
docker run --rm -v "${PWD}:/src" semgrep/semgrep semgrep scan `
  --config p/python --config p/typescript --config p/owasp-top-ten `
  --json --output /src/auditoria/sast/semgrep_report.json `
  /src/src /src/frontend/src
```

---

## Paso 6. DAST con OWASP ZAP Baseline (Integrante 2)

Ejecuta el Baseline Scan desde Docker contra el frontend y la API (en la red local del host):

```powershell
# Escaneo base contra el formulario /login (Frontend Next.js)
docker run --rm -v "${PWD}/auditoria/dast:/zap/wrk:rw" `
  ghcr.io/zaproxy/zaproxy:stable zap-baseline.py `
  -t http://host.docker.internal:3000/login `
  -r zap_frontend_login.html `
  -J zap_frontend_login.json `
  -I

# Escaneo base contra la API FastAPI (incluyendo OpenAPI/Swagger si aplica)
docker run --rm -v "${PWD}/auditoria/dast:/zap/wrk:rw" `
  ghcr.io/zaproxy/zaproxy:stable zap-baseline.py `
  -t http://host.docker.internal:8000/api/v1/ready `
  -r zap_backend_api.html `
  -J zap_backend_api.json `
  -I
```

*(Nota: `-I` evita que ZAP devuelva código de salida distinto de cero solo por warnings, guardando siempre los reportes HTML/JSON en `auditoria/dast/`).*

---

## Paso 7. Performance con k6 (Integrante 2)

Con `$TOKEN` obtenido en el Paso 4, ejecuta ambas pruebas contra el mismo endpoint y dataset:

```powershell
# Prueba 1: 10 usuarios virtuales durante 30s
docker run --rm -v "${PWD}/auditoria/performance:/scripts" `
  -e BASE_URL=http://host.docker.internal:8000 `
  -e CONDOMINIO_ID=3fa85f64-5717-4562-b3fc-2c963f66afa6 `
  -e AUTH_TOKEN=$TOKEN `
  -e VUS=10 `
  -e DURATION=30s `
  grafana/k6 run --summary-export=/scripts/k6_10vus_summary.json /scripts/k6_areas_comunes.js

# Prueba 2: 50 usuarios virtuales durante 30s
docker run --rm -v "${PWD}/auditoria/performance:/scripts" `
  -e BASE_URL=http://host.docker.internal:8000 `
  -e CONDOMINIO_ID=3fa85f64-5717-4562-b3fc-2c963f66afa6 `
  -e AUTH_TOKEN=$TOKEN `
  -e VUS=50 `
  -e DURATION=30s `
  grafana/k6 run --summary-export=/scripts/k6_50vus_summary.json /scripts/k6_areas_comunes.js
```

En una segunda terminal durante la corrida de 50 VUs, registra el consumo de recursos para identificar dónde se degrada:

```powershell
docker stats --no-stream condomanager-audit-backend condomanager-audit-postgres condomanager-audit-redis
```

---

## Paso 8. Apagar y limpiar el entorno de auditoría

```powershell
docker compose -p condomanager-auditoria --env-file .env.auditoria.local -f docker-compose.auditoria.yml down -v
```
