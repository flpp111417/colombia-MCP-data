const byId = (id) => document.getElementById(id);
const form = byId("form");
const input = byId("question");
const send = byId("send");
const statusLine = byId("status");
const answers = byId("answers");

const ADMIN_MESSAGE =
  "El chat no está disponible: el administrador debe recargar o renovar el servicio de IA.";

// Los textos externos entran siempre con textContent, para no interpretar su HTML.
function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function formatDate(isoDate) {
  const options = { dateStyle: "medium", timeZone: "UTC" };
  return new Date(`${isoDate}T00:00:00Z`).toLocaleDateString("es-CO", options);
}

// Chat

function showRemaining(count) {
  const amount = count === 1 ? "Te queda 1 pregunta" : `Te quedan ${count} preguntas`;
  statusLine.textContent = count > 0 ? `${amount} hoy.` : "No quedan preguntas por hoy.";
  send.disabled = count <= 0;
}

async function loadStatus() {
  try {
    const data = await (await fetch("/api/chat")).json();
    if (data.available) {
      showRemaining(data.remaining_questions);
    } else {
      statusLine.textContent = ADMIN_MESSAGE;
      send.disabled = true;
    }
  } catch {
    statusLine.textContent = "";
  }
}

function addAnswer(question) {
  const card = document.createElement("article");
  const answer = element(
    "p", "answer", "Consultando datos.gov.co… puede tardar un minuto.",
  );
  card.append(element("p", "question", question), answer);
  answers.prepend(card);
  return answer;
}

async function submitQuestion(event) {
  event.preventDefault();
  const question = input.value.trim();
  if (!question || send.disabled) return;
  const answer = addAnswer(question);
  send.disabled = true;
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await response.json();
    if (response.ok) {
      answer.textContent = data.answer;
      input.value = "";
    } else {
      answer.classList.add("error");
      answer.textContent = data.error;
    }
  } catch {
    answer.classList.add("error");
    answer.textContent = "No fue posible conectar. Intenta de nuevo.";
  }
  send.disabled = false;
  await loadStatus();
}

// Preguntas sugeridas

function popularItem(dataset) {
  const item = document.createElement("li");
  const details = element("p", "muted", "");
  const link = element("a", "", dataset.name);
  link.href = `https://www.datos.gov.co/d/${dataset.id}`;
  const facts = [
    dataset.publisher,
    `${dataset.weekly_views.toLocaleString("es-CO")} vistas en la semana`,
    dataset.data_updated_at && `datos del ${formatDate(dataset.data_updated_at)}`,
  ];
  details.append(link, ` · ${facts.filter(Boolean).join(" · ")}`);
  item.append(element("button", "suggestion", dataset.question), details);
  item.firstChild.type = "button";
  return item;
}

async function loadPopular() {
  const note = byId("popular-note");
  try {
    const response = await fetch("/api/popular");
    const data = await response.json();
    if (!response.ok) {
      note.textContent = data.error;
      return;
    }
    note.textContent =
      "Según las visitas de la última semana en datos.gov.co. " +
      `La lista se renueva cada día; esta es del ${formatDate(data.updated_on)}.`;
    byId("popular").replaceChildren(...data.datasets.map(popularItem));
  } catch {
    note.textContent = "No fue posible cargar la lista.";
  }
}

document.addEventListener("click", (event) => {
  const suggestion = event.target.closest(".suggestion");
  if (!suggestion) return;
  input.value = suggestion.textContent;
  input.focus();
});

form.addEventListener("submit", submitQuestion);
byId("command").textContent =
  `claude mcp add --transport http datos-colombia ${location.origin}/mcp`;
loadStatus();
loadPopular();
