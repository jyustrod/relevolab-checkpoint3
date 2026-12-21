const form = document.querySelector("#report-form");

if (form) {
  const sessionSelect = form.querySelector("#session_id");
  const type = form.querySelector("#category");
  const field = form.querySelector("#affected-field");
  const input = form.querySelector("#affected");
  const preview = form.querySelector("#impact-preview");

  function updateImpactPreview() {
    if (!preview || !sessionSelect) return;
    const option = sessionSelect.selectedOptions[0];
    const capacity = Number(option?.dataset?.capacity || 0);
    const attendees = Number(option?.dataset?.attendees || 0);
    if (!capacity || !type.value) {
      preview.hidden = true;
      preview.textContent = "";
      preview.className = "impact-preview";
      return;
    }

    let available = capacity;
    if (type.value === "room") {
      available = 0;
    } else if (type.value === "stations") {
      const affected = Number(input.value);
      if (!Number.isInteger(affected) || affected < 1 || affected > capacity) {
        preview.hidden = true;
        return;
      }
      available = capacity - affected;
    }

    const shortage = Math.max(0, attendees - available);
    preview.hidden = false;
    if (shortage > 0) {
      preview.className = "impact-preview is-shortage";
      preview.textContent = `Impacto estimado: ${available} puestos utilizables para ${attendees} asistentes (déficit de ${shortage} plazas · requiere alternativa o aplazamiento).`;
    } else {
      preview.className = "impact-preview is-ok";
      preview.textContent = `Impacto estimado: ${available} puestos utilizables para ${attendees} asistentes (sin déficit de plazas · seguimiento preventivo).`;
    }
  }

  function syncAffectedField() {
    const needsCount = type.value === "stations";
    field.hidden = !needsCount;
    input.disabled = !needsCount;
    input.required = needsCount;
    updateImpactPreview();
  }

  type.addEventListener("change", syncAffectedField);
  sessionSelect.addEventListener("change", updateImpactPreview);
  input.addEventListener("input", updateImpactPreview);
  syncAffectedField();
}

document.querySelectorAll("[data-count-for]").forEach((counter) => {
  const target = document.getElementById(counter.dataset.countFor);
  if (!target) return;
  const max = Number(target.getAttribute("maxlength") || 0);
  const update = () => {
    const len = target.value.trim().length;
    counter.textContent = max ? `${len} / ${max}` : `${len}`;
  };
  target.addEventListener("input", update);
  update();
});

document.querySelectorAll("[data-copy-target]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const target = document.getElementById(btn.dataset.copyTarget);
    if (!target) return;
    const text = target.textContent.trim();
    try {
      await navigator.clipboard.writeText(text);
      const original = btn.textContent;
      btn.textContent = "Aviso copiado";
      setTimeout(() => { btn.textContent = original; }, 2000);
    } catch {
      btn.textContent = "Selecciona y copia";
    }
  });
});
