const templateSelect = document.querySelector("#template");
const fieldsContainer = document.querySelector("#fields");
const templateStatus = document.querySelector("#template-status");
const outputName = document.querySelector("#output-name");
const generateButton = document.querySelector("#generate");
const message = document.querySelector("#message");
const downloadLink = document.querySelector("#download");
const outputFormat = document.querySelector("#output-format");

let currentTemplate = null;

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function setStatus(element, text, kind = "") {
  element.textContent = text;
  element.className = `status ${kind}`.trim();
}

function renderFields(fields) {
  fieldsContainer.replaceChildren();

  for (const field of fields) {
    const wrapper = document.createElement("div");
    wrapper.className = "field";

    const label = document.createElement("label");
    label.htmlFor = `field-${field.key}`;
    label.textContent = field.label;

    const input = document.createElement("input");
    input.id = `field-${field.key}`;
    input.name = field.key;
    input.type = field.type || "text";
    input.value = field.default || "";
    input.placeholder = field.label;

    wrapper.append(label, input);
    fieldsContainer.append(wrapper);
  }
}

async function loadTemplates() {
  try {
    const templates = await fetchJson("/api/templates");
    templateSelect.replaceChildren();

    if (templates.length === 0) {
      templateSelect.innerHTML = '<option value="">No DXF templates found</option>';
      setStatus(templateStatus, "Place DXF files in the master_data folder.", "error");
      return;
    }

    templateSelect.append(new Option("Select a template...", ""));
    for (const template of templates) {
      templateSelect.append(new Option(template.name, template.id));
    }

    setStatus(templateStatus, `${templates.length} template${templates.length === 1 ? "" : "s"} available.`);
  } catch (error) {
    setStatus(templateStatus, error.message, "error");
  }
}

templateSelect.addEventListener("change", async () => {
  downloadLink.classList.add("hidden");
  setStatus(message, "");
  fieldsContainer.replaceChildren();
  currentTemplate = null;

  if (!templateSelect.value) {
    setStatus(templateStatus, "Choose a master template.");
    return;
  }

  try {
    currentTemplate = await fetchJson(`/api/templates/${encodeURIComponent(templateSelect.value)}`);
    renderFields(currentTemplate.fields);
    outputName.value = currentTemplate.name;
    setStatus(templateStatus, `Loaded ${currentTemplate.filename}`);
  } catch (error) {
    setStatus(templateStatus, error.message, "error");
  }
});

generateButton.addEventListener("click", async () => {
  if (!currentTemplate) {
    setStatus(message, "Select a template first.", "error");
    return;
  }

  const fields = {};
  fieldsContainer.queryContainer = null;
  for (const input of fieldsContainer.querySelectorAll("input[name]")) {
    fields[input.name] = input.value;
  }

  generateButton.disabled = true;
  downloadLink.classList.add("hidden");
  setStatus(message, "Generating drawing...");

  try {
    const result = await fetchJson("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        template_id: currentTemplate.id,
        fields,
        output_name: outputName.value,
        output_format: outputFormat.value,
      }),
    });

    downloadLink.href = result.download_url;
    downloadLink.textContent = `Download ${result.filename}`;
    downloadLink.classList.remove("hidden");
    setStatus(message, `Generated successfully. ${result.changed_entities} text values updated.`, "success");
  } catch (error) {
    setStatus(message, error.message, "error");
  } finally {
    generateButton.disabled = false;
  }
});

loadTemplates();
