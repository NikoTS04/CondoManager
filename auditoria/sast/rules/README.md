# Reglas de revisión propias de CondoManager

`condomanager-custom.yml` contiene nueve reglas creadas para esta auditoría.
Su metadato `origin: custom-condomanager` permite distinguir sus coincidencias
de las de los packs públicos. No son reglas publicadas por Semgrep ni evidencia
de una verificación independiente: identifican patrones para triaje manual.

| Regla | Alcance y límite |
| :--- | :--- |
| `condomanager-jwt-secret-literal` | Literal asignado a `JWT_SECRET`; no evalúa guardas productivas ni variables de entorno |
| `condomanager-password-default-literal` | Defaults Python de contraseñas PostgreSQL/MinIO; no acredita una credencial en uso |
| `condomanager-postgres-dsn-literal` | DSN con credencial literal; puede marcar ejemplos y pruebas |
| `condomanager-token-localstorage` | Escritura de token/sesión en `localStorage`; no identifica ni demuestra un XSS |
| `condomanager-review-csv-formulas` | Heurística: escape de comillas dentro de una función cuyo nombre contiene `csv`; puede señalar funciones con neutralización adicional y omitir implementaciones distintas |
| `condomanager-review-api-exception` | `str(exc)` enviado mediante `APIError`; puede ser validación pública legítima |
| `condomanager-demo-password-literal` | Patrón de contraseñas demo; no implica secreto productivo |
| `condomanager-action-mutable-tag` | Referencias `uses: owner/action@v...`; duplicado semántico de la regla pública equivalente |
| `condomanager-minio-password-fallback` | Fallback `${MINIO_ROOT_PASSWORD:-...}`; requiere revisar el entorno y los puertos |

## Validación

```bash
docker run --rm -v "${PWD}:/src:ro" -w /src semgrep/semgrep semgrep scan \
  --validate --config auditoria/sast/rules/condomanager-custom.yml

docker run --rm -v "${PWD}:/src:ro" -w /src semgrep/semgrep semgrep scan \
  --test --config /src/auditoria/sast/rules /src/auditoria/sast/fixtures
```

Las nueve reglas tienen casos positivos y negativos anotados en fixtures
sintéticas `.py` y `.tsx`. Los casos generic de infraestructura están dentro
de una cadena Python, para evitar que el modo test trate el YAML como otro
archivo de configuración. Resultado: **9/9 tests de reglas aprobados** (el
contador corresponde a reglas, no al número total de anotaciones).

Los fixtures y las propias evidencias están excluidos de los targets del escaneo
real; sus datos sintéticos no cuentan como hallazgos del proyecto. Estas pruebas
comprueban coincidencias esperadas, no la explotabilidad ni la completitud de
las reglas. El flujo CSV concreto se verificó adicionalmente en
`auditoria/evidencias/csv_formula_reproduccion.txt`.
