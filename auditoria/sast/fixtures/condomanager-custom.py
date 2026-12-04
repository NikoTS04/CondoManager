# Casos sintéticos de reglas propias; no son código de la aplicación.
# ruleid: condomanager-jwt-secret-literal
JWT_SECRET: str = "fixture-key-not-for-use"
# ok: condomanager-jwt-secret-literal
JWT_SECRET: str = ""
# ok: condomanager-jwt-secret-literal
JWT_SECRET = obtener_secreto()
# ruleid: condomanager-password-default-literal
POSTGRES_PASSWORD: str = "fixture-password"
# ok: condomanager-password-default-literal
POSTGRES_PASSWORD: str = ""
# ruleid: condomanager-postgres-dsn-literal
DSN = "postgresql://fixture:fixture-password@localhost/db"
# ok: condomanager-postgres-dsn-literal
DSN = "postgresql://localhost/db"
# ruleid: condomanager-demo-password-literal
cuenta = {"password": "Fixture123!"}
# ok: condomanager-demo-password-literal
cuenta = {"password": obtener_secreto()}


def validar():
    try:
        operacion()
    except ValueError as exc:
        # ruleid: condomanager-review-api-exception
        raise APIError(422, "FORMATO", str(exc))


def validar_seguro():
    try:
        operacion()
    except ValueError:
        # ok: condomanager-review-api-exception
        raise APIError(422, "FORMATO", "Formato inválido")


# El motor generic revisa el contenido textual; los demás parsers ven un literal.
infra = """
steps:
  # ruleid: condomanager-action-mutable-tag
  - uses: fixture/action@v1
  # ok: condomanager-action-mutable-tag
  - uses: fixture/action@0123456789abcdef0123456789abcdef01234567
environment:
  # ruleid: condomanager-minio-password-fallback
  MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD:-fixture-password}
  # ok: condomanager-minio-password-fallback
  OTRO_PASSWORD: ${MINIO_ROOT_PASSWORD:?Se requiere secreto}
"""
