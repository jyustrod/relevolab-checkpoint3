const form = document.querySelector("#report-form");

if (form) {
  const type = form.querySelector("#category");
  const field = form.querySelector("#affected-field");
  const input = form.querySelector("#affected");

  function syncAffectedField() {
    const needsCount = type.value === "stations";
    field.hidden = !needsCount;
    input.disabled = !needsCount;
    input.required = needsCount;
  }

  type.addEventListener("change", syncAffectedField);
  syncAffectedField();
}
