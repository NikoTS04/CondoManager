// Casos sintéticos; no se incluyen como hallazgos del proyecto.
// ruleid: condomanager-token-localstorage
localStorage.setItem("condo_token", sesion.access_token);
// ok: condomanager-token-localstorage
localStorage.setItem("tema", "oscuro");
// ruleid: condomanager-demo-password-literal
const demo = {password: "Fixture123!"};
// ok: condomanager-demo-password-literal
const cuenta = {password: secreto};

function exportarCsv(texto: string) {
  // ruleid: condomanager-review-csv-formulas
  return texto.replace(/"/g, '""');
}

function escaparHtml(texto: string) {
  // ok: condomanager-review-csv-formulas
  return texto.replace(/"/g, '""');
}
