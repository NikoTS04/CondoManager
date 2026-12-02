"""Plantilla común de simulación. Nunca contacta bancos ni acredita una transferencia."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont


def generar_voucher_simulado(request, moneda: str) -> bytes:
    imagen = Image.new("RGB", (960, 680), "#f4f6f8")
    dibujo = ImageDraw.Draw(imagen)
    titulo = ImageFont.load_default(size=32)
    texto = ImageFont.load_default(size=22)
    dibujo.rounded_rectangle((32, 32, 928, 648), radius=24, fill="white", outline="#d1d5db")
    dibujo.text((64, 64), "CondoManager | SOLICITUD DE PAGO", fill="#1f2937", font=titulo)
    dibujo.rounded_rectangle((64, 132, 896, 200), radius=10, fill="#fff3cd")
    dibujo.text((84, 150), "EN REVISION POR JUNTA", fill="#78350f", font=texto)
    filas = (
        f"Canal: {request.banco}",
        f"Importe: {moneda} {request.monto:.2f}",
        f"Fecha: {request.fecha_operacion.isoformat()}",
        f"Operacion: {request.numero_operacion}",
        "Estado: EN REVISION POR JUNTA",
        "La recepcion del comprobante no cancela la deuda.",
        "Plantilla automatica comun para todos los usuarios.",
    )
    for posicion, fila in enumerate(filas):
        dibujo.text((64, 238 + posicion * 48), fila, fill="#374151", font=texto)
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    return salida.getvalue()
