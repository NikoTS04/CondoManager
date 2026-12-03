"""Generación del balance PDF desde un snapshot cerrado."""

from datetime import UTC, datetime
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

LIMA = ZoneInfo("America/Lima")


def _fecha(valor: datetime) -> str:
    return valor.astimezone(LIMA).strftime("%d/%m/%Y %H:%M")


def _etiqueta_dinero(moneda: str) -> str:
    return "S/" if moneda == "PEN" else "US$"


def _parrafo(texto: object) -> str:
    return escape(str(texto))


def generar_balance_pdf(
    *,
    condominio_nombre: str,
    contenido: dict,
    hash_contenido: str,
    cerrado_en: datetime,
    solo_resumen: bool = False,
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        LongTable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buffer = BytesIO()
    estilos = getSampleStyleSheet()
    titulo = estilos["Title"]
    titulo.fontSize = 17
    titulo.spaceAfter = 4
    subtitulo = estilos["Heading2"]
    subtitulo.fontSize = 12
    subtitulo.spaceBefore = 10
    subtitulo.spaceAfter = 4
    celda = estilos["BodyText"]
    celda.fontSize = 8
    celda.leading = 10

    moneda = contenido["moneda"]
    simbolo = _etiqueta_dinero(moneda)
    periodo = contenido["periodo"]
    story = [
        Paragraph(
            "Balance Mensual — resumen público" if solo_resumen else "Balance Mensual", titulo
        ),
        Paragraph(_parrafo(condominio_nombre), estilos["Heading3"]),
        Spacer(1, 6),
    ]

    metadatos = [
        ["Periodo", periodo],
        ["Moneda", moneda],
        ["Corte", contenido["fecha_corte"]],
        ["Fecha de cierre", _fecha(cerrado_en)],
        ["Fecha de generación", _fecha(datetime.now(UTC))],
    ]
    tabla_meta = Table(metadatos, colWidths=[4 * cm, 11 * cm])
    tabla_meta.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.extend([tabla_meta, Spacer(1, 8)])

    def agregar_tabla(titulo_seccion: str, cabecera: list[str], filas: list[list], anchos: list):
        if solo_resumen and titulo_seccion not in ("Resumen ejecutivo", "Recaudación"):
            return
        story.append(Paragraph(titulo_seccion, subtitulo))
        if not filas:
            story.append(Paragraph("Sin movimientos.", celda))
            return
        datos = [[Paragraph(_parrafo(valor), celda) for valor in cabecera]]
        datos.extend([Paragraph(_parrafo(valor), celda) for valor in fila] for fila in filas)
        tabla = LongTable(datos, colWidths=anchos, repeatRows=1)
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF7")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B8C4D6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(tabla)

    resumen = contenido["resumen"]
    agregar_tabla(
        "Resumen ejecutivo",
        ["Concepto", "Importe"],
        [
            ["Ingresos conciliados", f"{simbolo} {resumen['ingresos']}"],
            ["Egresos ejecutados", f"{simbolo} {resumen['egresos']}"],
            ["Flujo de caja neto", f"{simbolo} {resumen['flujo_neto']}"],
            ["Saldo de caja al corte", f"{simbolo} {resumen['saldo_caja']}"],
            ["Cuentas por cobrar", f"{simbolo} {resumen['cuentas_por_cobrar']}"],
            *(
                [["Reserva manual demostrativa", f"{simbolo} {resumen['fondo_reserva']}"]]
                if resumen.get("fondo_reserva") is not None
                else []
            ),
        ],
        [10 * cm, 7 * cm],
    )

    recaudacion = contenido["recaudacion"]
    agregar_tabla(
        "Recaudación",
        ["Indicador", "Valor"],
        [
            ["Emitido del periodo", f"{simbolo} {recaudacion['emitido']}"],
            ["Cobrado en el periodo", f"{simbolo} {recaudacion['cobrado']}"],
            ["Pendiente del periodo", f"{simbolo} {recaudacion['pendiente']}"],
            ["Unidades al día", str(recaudacion["unidades_al_dia"])],
            ["Unidades deudoras", str(recaudacion["unidades_deudoras"])],
        ],
        [10 * cm, 7 * cm],
    )

    agregar_tabla(
        "Ingresos conciliados",
        ["Unidad", "Fecha", "Importe"],
        [
            [fila["unidad"], fila["fecha"], f"{simbolo} {fila['monto']}"]
            for fila in contenido["ingresos"]["detalle"]
        ],
        [9 * cm, 3 * cm, 5 * cm],
    )

    agregar_tabla(
        "Egresos ejecutados",
        ["Proveedor", "Concepto", "Fecha", "Importe"],
        [
            [
                fila["proveedor"],
                fila["concepto"],
                fila["fecha"],
                f"{simbolo} {fila['monto']}",
            ]
            for fila in contenido["egresos"]["detalle"]
        ],
        [5.2 * cm, 5.2 * cm, 3 * cm, 3.4 * cm],
    )

    if contenido["egresos"]["reversos"]:
        agregar_tabla(
            "Reversos de egresos",
            ["Proveedor", "Concepto", "Fecha", "Importe"],
            [
                [
                    fila["proveedor"],
                    fila["concepto"],
                    fila["fecha"],
                    f"{simbolo} {fila['monto']}",
                ]
                for fila in contenido["egresos"]["reversos"]
            ],
            [5.2 * cm, 5.2 * cm, 3 * cm, 3.4 * cm],
        )

    agregar_tabla(
        "Caja operativa",
        ["Cuenta", "Moneda", "Saldo"],
        [
            [fila["referencia"], fila["moneda"], f"{simbolo} {fila['saldo']}"]
            for fila in contenido["caja"]["cuentas"]
        ],
        [9 * cm, 3 * cm, 5 * cm],
    )

    agregar_tabla(
        "Cuentas por cobrar",
        ["Unidad", "Periodo", "Vencimiento", "Antigüedad", "Importe"],
        [
            [
                fila["unidad"],
                fila["periodo"],
                fila["fecha_vencimiento"],
                fila["antiguedad"],
                f"{simbolo} {fila['monto']}",
            ]
            for fila in contenido["cuentas_por_cobrar"]["detalle"]
        ],
        [5.2 * cm, 2.4 * cm, 3 * cm, 2.6 * cm, 3.6 * cm],
    )

    story.extend(
        [
            Spacer(1, 8),
            Paragraph(
                _parrafo(
                    f"Documento generado desde el cierre inmutable {periodo}. "
                    f"Hash: {hash_contenido}"
                ),
                celda,
            ),
        ]
    )

    documento = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Balance Mensual {periodo}",
        author="CondoManager",
    )
    documento.build(story)
    return buffer.getvalue()
