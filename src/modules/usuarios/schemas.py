"""Esquemas Pydantic para el Dominio de Usuarios y Autenticación (PROC-05)."""

from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from src.core.roles import RolUsuario, TipoRelacion


class LoginRequest(BaseModel):
    """Solicitud de inicio de sesión con credenciales."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., max_length=120, description="Correo electrónico registrado")
    password: SecretStr = Field(..., max_length=128, description="Contraseña")
    condominio_id: UUID | None = None

    @field_validator("email")
    @classmethod
    def validar_email(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("El correo electrónico no puede contener caracteres nulos.")
        return value


class CrearUsuarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: SecretStr = Field(min_length=8, max_length=128)
    nombre: str = Field(min_length=1, max_length=80)
    apellido: str = Field(min_length=1, max_length=80)
    documento_identidad: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{5,19}$")
    telefono: str | None = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("documento_identidad")
    @classmethod
    def normalizar_documento(cls, value: str) -> str:
        return value.upper()


class CambiarEstadoUsuarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    esta_activo: bool = Field(strict=True)


class CuentaUsuarioResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    nombre: str
    apellido: str
    telefono: str | None
    documento_identidad: str
    esta_activo: bool
    creado_en: datetime


RolContextual = Literal["ADMIN_JUNTA", "AUDITOR", "RESIDENTE"]


class AsignarRolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rol: RolContextual


class AsignacionRolResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    usuario_id: UUID
    condominio_id: UUID
    rol: RolUsuario
    es_activo: bool


class CuentaUsuarioConRolResponse(CuentaUsuarioResponse):
    rol: RolUsuario
    rol_activo: bool
    es_superadmin: bool


UsoSelector = Literal["SALIENTE_INQUILINO", "SALIENTE_JUNTA", "ENTRANTE", "ASIGNACION"]


class UnidadCandidato(BaseModel):
    departamento_id: UUID
    edificio_nombre: str
    numero: str
    tipo_relacion: TipoRelacion


class CandidatoUsuario(BaseModel):
    id: UUID
    nombre: str
    apellido: str
    email: str
    unidades: list[UnidadCandidato] = Field(default_factory=list)


class VinculoDepartamentoDTO(BaseModel):
    """La tenencia se resuelve por UUID de unidad, no por rol ni número."""

    model_config = ConfigDict(extra="forbid")

    departamento_id: UUID
    numero: str = Field(min_length=1)
    tipo_relacion: TipoRelacion
    es_activo: bool = True


class DepartamentoPortalDTO(BaseModel):
    id: UUID
    condominio_id: UUID
    edificio_id: UUID
    edificio_nombre: str
    numero: str
    piso: int
    coeficiente: Decimal
    saldo_a_favor: Decimal
    estado_financiero: str
    activo: bool
    deuda_vencida: Decimal


class AsignarVinculoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo_relacion: TipoRelacion


class VinculoUsuarioResponse(BaseModel):
    id: UUID
    usuario_id: UUID
    condominio_id: UUID
    departamento_id: UUID
    numero: str
    edificio_id: UUID
    edificio_nombre: str
    tipo_relacion: TipoRelacion
    es_activo: bool
    departamento_activo: bool


class UsuarioDTO(BaseModel):
    """Información pública y contexto del usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    nombre: str
    apellido: str
    rol: RolUsuario
    condominio_id: Optional[str]
    condominio_nombre: str | None = None
    departamentos: List[VinculoDepartamentoDTO] = Field(default_factory=list)


class TokenResponse(BaseModel):
    """Respuesta con token JWT de acceso emitido."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Segundos de validez del token")
    usuario: UsuarioDTO


class UserContextResponse(UsuarioDTO):
    """Contexto de sesión activo para el usuario autenticado."""


class InvitarUsuarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    nombre: str = Field(min_length=1, max_length=80)
    apellido: str = Field(min_length=1, max_length=80)
    documento_identidad: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{5,19}$")
    telefono: str | None = Field(default=None, max_length=20)

    _email = field_validator("email")(CrearUsuarioRequest.normalizar_email.__func__)
    _documento = field_validator("documento_identidad")(
        CrearUsuarioRequest.normalizar_documento.__func__
    )


class ActivarUsuarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=40, max_length=128)
    password: SecretStr = Field(min_length=8, max_length=128)


class ActivacionResponse(BaseModel):
    estado: Literal["ACTIVADO"]
    mensaje: str


class InvitacionResponse(BaseModel):
    id: UUID
    usuario_id: UUID
    email: str
    estado: Literal["PENDIENTE", "UTILIZADA", "EXPIRADA", "REVOCADA"]
    expira_en: datetime
    creado_en: datetime
    notificacion_id: UUID
    estado_correo: str


class RelevoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tipo: Literal["JUNTA", "INQUILINO"]
    saliente_id: UUID
    entrante_id: UUID
    departamento_id: UUID | None = None
    rol_saliente: Literal["RESIDENTE", "AUDITOR"] | None = None


class RelevoResponse(BaseModel):
    operacion_id: UUID
    tipo: Literal["JUNTA", "INQUILINO"]
    saliente_id: UUID
    entrante_id: UUID
    estado: Literal["CONFIRMADO"] = "CONFIRMADO"
