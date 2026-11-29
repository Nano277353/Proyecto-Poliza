"use strict";

// Los formularios se envían normalmente a Django; JavaScript sólo facilita la captura.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-add-formset]");
  if (!button) return;
  const prefix = button.dataset.addFormset;
  const group = Array.from(document.querySelectorAll("[data-formset-prefix]"))
    .find((element) => element.dataset.formsetPrefix === prefix);
  const total = document.getElementById(`id_${prefix}-TOTAL_FORMS`);
  const template = group?.querySelector("template[data-empty-form]");
  const rows = group?.querySelector("[data-formset-rows]");
  if (!total || !template || !rows) return;
  event.preventDefault();
  const index = Number.parseInt(total.value, 10);
  if (!Number.isInteger(index) || index < 0 || index >= 500) return;
  rows.insertAdjacentHTML("beforeend", template.innerHTML.replaceAll("__prefix__", index));
  total.value = String(index + 1);
  rows.lastElementChild?.querySelector("input:not([type=hidden]),select,textarea")?.focus();
});

function mostrarCamposDeSeguro() {
  const tipo = document.querySelector('select[name="tipo"]');
  if (!tipo) return;
  const esAuto = tipo.value === "autos";
  document.querySelectorAll("[data-auto-fields]").forEach((element) => {
    element.hidden = !esAuto;
  });
  document.querySelectorAll("[data-danios-fields]").forEach((element) => {
    element.hidden = esAuto;
  });
}

document.addEventListener("change", (event) => {
  if (event.target.matches('select[name="tipo"]')) mostrarCamposDeSeguro();
});
mostrarCamposDeSeguro();

// Búsqueda mientras se escribe (RF-17). Sin JavaScript, el formulario abre /buscar/.
(() => {
  const form = document.querySelector("[data-busqueda]");
  const input = form?.querySelector('input[name="q"]');
  const lista = form?.querySelector("[data-busqueda-resultados]");
  if (!form || !input || !lista) return;
  let espera;
  let peticion;

  const cerrar = () => {
    lista.hidden = true;
    input.setAttribute("aria-expanded", "false");
  };

  const mostrar = (resultados, mensaje) => {
    lista.replaceChildren();
    if (mensaje) {
      const item = document.createElement("li");
      item.className = "buscador-vacio";
      item.textContent = mensaje;
      lista.append(item);
    }
    for (const resultado of resultados) {
      const item = document.createElement("li");
      const enlace = document.createElement("a");
      enlace.href = resultado.url;
      const titulo = document.createElement("strong");
      titulo.textContent = resultado.titulo;
      const detalle = document.createElement("small");
      detalle.textContent = resultado.detalle;
      enlace.append(titulo, detalle);
      item.append(enlace);
      lista.append(item);
    }
    lista.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };

  input.addEventListener("input", () => {
    clearTimeout(espera);
    const texto = input.value.trim();
    if (texto.length < 2) {
      peticion?.abort();
      cerrar();
      return;
    }
    espera = setTimeout(async () => {
      peticion?.abort();
      peticion = new AbortController();
      const url = `${form.action}?formato=json&q=${encodeURIComponent(texto)}`;
      try {
        const respuesta = await fetch(url, { signal: peticion.signal, headers: { Accept: "application/json" } });
        const datos = await respuesta.json();
        if (datos.error) mostrar([], datos.error);
        else mostrar(datos.resultados, datos.resultados.length ? "" : "Sin coincidencias.");
      } catch (error) {
        if (error.name !== "AbortError") mostrar([], "No se pudo buscar. Intenta de nuevo.");
      }
    }, 250);
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") cerrar();
  });
  document.addEventListener("click", (event) => {
    if (!form.contains(event.target)) cerrar();
  });
})();
