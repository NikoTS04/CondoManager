"""Punto de entrada principal de la API de CondoManager."""

from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from src.core.config import settings
from src.core.errors import (
    APIError,
    ErrorResponse,
    api_error_handler,
    http_error_handler,
    request_validation_handler,
    unexpected_error_handler,
)
from src.core.health import router as health_router
from src.core.jobs import router as jobs_router
from src.core.readiness import router as readiness_router
from src.modules.alertas_contratos.router import router as alertas_contratos_router
from src.modules.condominios.condiciones_pago import router as condiciones_pago_router
from src.modules.condominios.estructura.router import router as estructura_router
from src.modules.condominios.router import router as condominios_router
from src.modules.cuotas.distribucion.router import router as distribucion_router
from src.modules.cuotas.estado_cuenta import router as estado_cuenta_router
from src.modules.cuotas.presupuestos.router import router as presupuestos_router
from src.modules.cuotas.prorrateo_api import router as prorrateo_router
from src.modules.cuotas.router import router as cuotas_router
from src.modules.egresos.router import router as egresos_router
from src.modules.excepciones.router import router as excepciones_router
from src.modules.incidencias.router import router as incidencias_router
from src.modules.notificaciones.eventos_mailjet import router as eventos_mailjet_router
from src.modules.notificaciones.monitoreo import router as monitoreo_router
from src.modules.notificaciones.router import router as notificaciones_router
from src.modules.pagos.fondos_api import router as fondos_router
from src.modules.pagos.router import router as pagos_router
from src.modules.proveedores.router import router as proveedores_router
from src.modules.reportes.router import router as reportes_router
from src.modules.reservas.areas.router import router as areas_router
from src.modules.reservas.bloqueos import router as bloqueos_router
from src.modules.reservas.router import router as reservas_router
from src.modules.usuarios.router import router as usuarios_router

app = FastAPI(
    title="CondoManager API",
    description="Sistema Automatizado de Gestión de Pagos, Morosidad y Reservas para Condominios (SDD)",
    version="0.1.0",
    responses={
        codigo: {"model": ErrorResponse} for codigo in (400, 401, 403, 404, 409, 413, 415, 422, 503)
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(APIError, api_error_handler)
app.add_exception_handler(RequestValidationError, request_validation_handler)
app.add_exception_handler(HTTPException, http_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)


@app.middleware("http")
async def correlacion_seguridad(request: Request, call_next):
    try:
        correlacion = str(UUID(request.headers.get("X-Correlation-ID", "")))
    except ValueError:
        correlacion = str(uuid4())
    request.state.correlacion = correlacion
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlacion
    return response


app.include_router(readiness_router)
app.include_router(usuarios_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(condominios_router, prefix="/api/v1")
app.include_router(condiciones_pago_router, prefix="/api/v1")
app.include_router(estructura_router, prefix="/api/v1")
app.include_router(cuotas_router, prefix="/api/v1")
app.include_router(estado_cuenta_router, prefix="/api/v1")
app.include_router(presupuestos_router, prefix="/api/v1")
app.include_router(prorrateo_router, prefix="/api/v1")
app.include_router(distribucion_router, prefix="/api/v1")
app.include_router(pagos_router, prefix="/api/v1")
app.include_router(fondos_router, prefix="/api/v1")
app.include_router(reservas_router, prefix="/api/v1")
app.include_router(areas_router, prefix="/api/v1")
app.include_router(bloqueos_router, prefix="/api/v1")
app.include_router(notificaciones_router, prefix="/api/v1")
app.include_router(monitoreo_router, prefix="/api/v1")
app.include_router(incidencias_router, prefix="/api/v1")
app.include_router(excepciones_router, prefix="/api/v1")
app.include_router(proveedores_router, prefix="/api/v1")
app.include_router(alertas_contratos_router, prefix="/api/v1")
app.include_router(eventos_mailjet_router, prefix="/api/v1")
app.include_router(egresos_router, prefix="/api/v1")
app.include_router(reportes_router, prefix="/api/v1")


@app.get("/health", tags=["Sistema"])
@app.get("/api/v1/health", tags=["Sistema"])
async def health_check():
    """Endpoint de comprobación de salud del servicio."""
    return {
        "status": "ok",
        "service": "CondoManager Core API",
        "methodology": "Spec-Driven Development (SDD)",
        "docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=True)
