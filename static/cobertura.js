// Filtra la lista de comunas mientras se escribe, sin importar tildes ni mayúsculas.
const simple = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const campo = document.getElementById("comuna");
campo.addEventListener("input", () => {
  const buscado = simple(campo.value);
  let visibles = 0;
  for (const zona of document.querySelectorAll(".zona")) {
    let enZona = 0;
    for (const fila of zona.querySelectorAll("li")) {
      fila.hidden = !simple(fila.dataset.comuna).includes(buscado);
      if (!fila.hidden) enZona++;
    }
    zona.hidden = enZona === 0;
    visibles += enZona;
  }
  document.getElementById("sin-comuna").hidden = visibles > 0;
});
