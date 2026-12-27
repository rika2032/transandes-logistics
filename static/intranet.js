// Evita el doble envío y avisa que la tarea está en marcha.
for (const formulario of document.querySelectorAll("form[data-espera]")) {
  formulario.addEventListener("submit", () => {
    const boton = formulario.querySelector("button");
    boton.disabled = true;
    boton.textContent = formulario.dataset.espera;
  });
}
