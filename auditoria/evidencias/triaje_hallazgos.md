# Triaje del SAST ampliado — 2026-12-04 UTC

## Resultado y criterio

Semgrep `1.187.0`: **170 coincidencias**, 86 de reglas públicas y 84 de reglas
propias; 350 archivos, 539 reglas aplicadas y 0 errores. Son alertas para revisar,
no 170 vulnerabilidades confirmadas. Hay duplicados semánticos: las 50 referencias
mutables de Actions están señaladas por una regla pública y otra propia.

Se seleccionaron **cuatro debilidades/riesgos de seguridad distintos**, con
severidad contextual Media. La comprobación fue estática, excepto la reproducción
local e inocua del codificador CSV y sus esquemas de entrada. No se ha demostrado
explotación en producción. Los identificadores, líneas y origen de las alertas
están respaldados por `../sast/hallazgos_seleccionados.json` y el reporte original
`../sast/semgrep_expanded_report.json`.

## SAST-01 — Fórmulas sin neutralizar en exportación CSV

- **Origen:** regla propia `condomanager-review-csv-formulas`, `WARNING`.
- **Ubicación del match:** `frontend/src/features/junta/EstructuraCondominio.tsx:45`.
- **Flujo revisado:** función `descargarCsv` en líneas 38–58; exportación de datos
  de departamentos y edificios en 337–348. Los valores `d.numero` y
  `e?.nombre_bloque` se incorporan al CSV. El escape de comillas/comas/saltos de
  línea no neutraliza el prefijo de fórmula.
- **Entrada:** `src/modules/condominios/estructura/schemas.py:11–37` solo impone
  longitud, eliminación de espacios y rechazo del carácter nulo; permite `=1+1`.
  `service.py:120–148` persiste el resultado validado, tras autorizar al gestor.
- **Prueba:** `csv_formula_reproduccion.txt` ejecuta el codificador extraído del
  archivo real en Node y los esquemas reales de Pydantic. La celda `=1+1` se
  conserva literalmente y los esquemas la aceptan. No se abrió Excel/LibreOffice,
  no se evaluó la fórmula y no se modificó la base de datos.
- **¿Falso positivo?:** No para el escape incompleto confirmado manualmente.
  La regla es heurística: por sí sola no prueba el flujo ni detecta todas las
  implementaciones CSV. La descarga de plantilla estática (496–500) no constituye
  un segundo hallazgo.
- **Severidad / categoría:** Media; CWE-1236, OWASP A03:2021.
- **Condición e impacto:** requiere acceso de gestión para introducir el valor y
  que otra persona abra el CSV en un programa que interprete fórmulas. Puede
  alterar la interpretación del reporte o inducir acciones mediante fórmulas.
  No se afirma ejecución arbitraria de código ni exfiltración demostrada.
- **Remediación:** neutralizar prefijos `=`, `+`, `-`, `@` y caracteres de control
  relevantes antes del escape CSV, por ejemplo anteponiendo un apóstrofo según
  el consumidor. Añadir casos para campos de texto, comillas, tabuladores y
  saltos de línea; validar el resultado en los programas destino.

## SAST-02 — Token persistente accesible desde JavaScript

- **Origen:** regla propia `condomanager-token-localstorage`, `WARNING`.
- **Ubicación:** `frontend/src/context/AuthContext.tsx:114`, con perfil/PII en 115,
  y restauración desde `localStorage` en 144–151.
- **¿Falso positivo?:** No como debilidad de almacenamiento: el Bearer token se
  guarda en texto legible por scripts del mismo origen. Esto **no demuestra un
  XSS** ni una sesión robada. Es un riesgo de diseño condicionado a ejecución de
  JavaScript no confiable en ese origen.
- **Severidad / categoría:** Media; CWE-922, OWASP A07:2021.
- **Mitigaciones presentes:** limpieza al revocar sesión (126–135), revalidación
  contra `/auth/me` y comprobación de estado/permisos en backend
  (`src/core/security.py:207–229`), además de expiración del JWT. Modificar el
  perfil almacenado no basta para elevar privilegios en el servidor.
- **Impacto:** un script malicioso en el origen puede leer el token y utilizarlo
  durante su vigencia; el perfil persistido añade exposición de datos personales.
- **Remediación:** valorar un BFF/sesión en cookie `HttpOnly`, `Secure` y
  `SameSite`, con protección CSRF cuando corresponda; minimizar datos persistidos
  y vida útil. Reducir vectores XSS y revisar CSP como defensa complementaria.

## SAST-03 — Contraseña root MinIO de respaldo y puertos publicados

- **Origen:** regla propia `condomanager-minio-password-fallback`, `WARNING`.
- **Ubicación:** `docker-compose.yml:25`; usuario root en 24 y publicaciones
  `9000:9000`, `9001:9001` sin IP loopback en 27–28.
- **¿Falso positivo?:** No para la configuración débil versionada. El fallback
  permite iniciar sin proporcionar una contraseña exclusiva. La accesibilidad
  desde otra máquina depende del host/firewall y de que el servicio inicie.
- **Severidad / categoría:** Media contextual; CWE-1392, OWASP A05:2021.
- **Condición:** usar el Compose general sin sobrescribir `MINIO_ROOT_PASSWORD`.
  MinIO **no está** en `docker-compose.auditoria.yml`; no se confirma exposición
  del entorno aislado ni una credencial productiva vigente.
- **Impacto:** acceso administrativo al almacenamiento si el servicio arranca
  con el default conocido y es alcanzable desde una red no confiable.
- **Remediación:** exigir `${MINIO_ROOT_PASSWORD:?Debe definirse un secreto}`,
  eliminar fallbacks conocidos y restringir publicaciones a loopback/red privada
  cuando proceda. Separar credenciales administrativas de las del servicio.

## SAST-04 — Referencias mutables de GitHub Actions

- **Origen:** regla **pública**
  `yaml.github-actions.security.github-actions-mutable-action-tag.github-actions-mutable-action-tag`,
  `WARNING`; corroborada por `condomanager-action-mutable-tag` (propia).
- **Ubicación representativa:** `.github/workflows/cd.yml:40`.
- **¿Falso positivo?:** No como debilidad de integridad de la cadena de suministro.
  `docker/login-action@v4` está fijada a un tag, no a un commit SHA. Hay 50
  referencias señaladas por cada regla, no 100 vulnerabilidades diferentes.
- **Severidad / categoría:** Media contextual; CWE-829, OWASP A08:2021.
- **Condición e impacto:** si se mueve/compromete una referencia de un proveedor,
  el workflow puede ejecutar código diferente bajo el mismo tag. El paso recibe
  `GITHUB_TOKEN` y el job tiene `packages: write` (22, 40–44), por lo que el impacto
  potencial incluye la publicación de imágenes. No se detectó compromiso de una
  acción, token expuesto o permisos `write-all`.
- **Remediación:** fijar Actions externas a un SHA completo verificado, mantener
  un comentario de versión y automatizar actualizaciones de SHA con revisión.
  Mantener permisos mínimos por job.

## Falsos positivos revisados y candidatos no seleccionados

| Regla / muestra | Evaluación manual |
| :--- | :--- |
| `use-defused-xml` en `src/modules/reportes/pdf.py:5` y `src/modules/cuotas/documentos_prorrateo.py:5` | **Falsos positivos para XXE:** importan `xml.sax.saxutils.escape` para escapar texto, no para parsear XML externo. En `pdf.py:19–20` se ve el uso seguro. |
| `formatted-sql-query` y `sqlalchemy-execute-raw-query` en `migrations/versions/20261130_0030_excepciones_persistidas.py:16` | **Falsos positivos para SQLi en esta muestra:** la interpolación es `CONDOMINIO_SISTEMA`, UUID constante del módulo (12); no hay entrada del usuario. No se extrapola este dictamen a las demás consultas. |
| `non-literal-import` en `scripts/reconciliar_esquema_20261026.py:165` | **Falso positivo en esta muestra:** `nombre` procede de la tupla literal `REVISIONES` (53–60); no es un nombre de módulo suministrado por una petición. |
| `condomanager-review-api-exception` en `src/modules/reportes/service.py:48` | **Falso positivo para filtración de secretos en esta ruta:** `rango_periodo` produce errores de formato/fecha (`snapshot.py:37–44`); no se evidenció una excepción de proveedor o credenciales. |
| JWT/credenciales por defecto en `src/core/config.py` | Defaults reales, pero la validación productiva bloquea el JWT de desarrollo (97–113); el Compose aislado lo sobrescribe. No se elevan a vulnerabilidad productiva confirmada ni se usan para inflar el conteo. |
| Contraseñas demo en código/automatización | Literales intencionales; el riesgo depende de ejecutar los seeds en un entorno inapropiado. No se asumen credenciales productivas ni se cuentan por cada cuenta. |
| Otras alertas SQL en migraciones y scripts | **Pendientes de triaje individual.** Que Semgrep asigne `ERROR` no confirma SQLi; hay que identificar el origen de cada valor y el contexto administrativo. |

Las categorías de Semgrep (`ERROR`, `WARNING`, `INFO`) se conservan en el JSON;
la severidad del informe es una valoración contextual separada. La ejecución
inicial de 0 hallazgos y la limitación de acceso a alertas CodeQL permanecen
registradas. El nuevo alcance y las reglas de auditoría explican el aumento de
alertas sin cambios en el código de la aplicación.
