import { formatMoney, type Moneda } from "@/lib/money";

export function VoucherPagoPreview({ banco, monto, moneda }: { banco: string; monto: string; moneda: Moneda }) {
  return (
    <figure className="rounded-xl border border-line bg-canvas p-4">
      <svg viewBox="0 0 600 300" role="img" aria-label={`Solicitud de pago por ${banco || "canal por elegir"}`} className="mx-auto w-full max-w-md rounded-lg border border-line bg-white">
        <rect x="24" y="24" width="552" height="252" rx="14" fill="#fff" />
        <text x="48" y="62" fill="#1f2937" fontSize="20" fontWeight="700">CondoManager</text>
        <rect x="48" y="82" width="504" height="42" rx="8" fill="#fff3cd" />
        <text x="64" y="108" fill="#78350f" fontSize="16" fontWeight="700">SOLICITUD DE PAGO · EN REVISIÓN</text>
        <text x="48" y="160" fill="#374151" fontSize="18">Canal: {banco || "Por elegir"}</text>
        <text x="48" y="196" fill="#374151" fontSize="22" fontWeight="700">{formatMoney(monto, moneda)}</text>
        <text x="48" y="238" fill="#6b7280" fontSize="15">Pendiente de revisión por la junta</text>
      </svg>
      <figcaption className="mt-3 text-xs text-muted">
        Plantilla por defecto para todos. Generaremos la imagen con tu canal, importe,
        fecha y número de operación. La junta debe aprobar el comprobante para aplicar el pago.
      </figcaption>
    </figure>
  );
}
