const form = document.querySelector("#notification");
const recipient = document.querySelector("#recipient");
const subject = document.querySelector("#subject");
const message = document.querySelector("#message");
const file = document.querySelector("#attachment");
const counter = document.querySelector("#counter");
const result = document.querySelector("#result");
const submit = document.querySelector("#submit");
const refresh = document.querySelector("#refresh");
const list = document.querySelector("#journal-list");
const journalState = document.querySelector("#journal-state");
const csrf = document.querySelector('meta[name="csrf-token"]').content;
const statusLabels = {sent: "Принято сервисом", demo: "Демо", error: "Ошибка"};
const dates = new Intl.DateTimeFormat("ru-RU", {dateStyle: "short", timeStyle: "medium"});

function updateForm() {
  const email = form.elements.channel.value === "email";
  recipient.type = email ? "email" : "text";
  recipient.placeholder = email ? "name@example.com" : "123456789 или @channel";
  document.querySelector("#recipient-help").hidden = email;
  document.querySelector("#subject-group").hidden = !email;
  subject.disabled = !email;
  const limit = !email && file.files.length ? 1024 : 4000;
  message.maxLength = limit;
  counter.textContent = message.value.length + " / " + limit;
  message.setCustomValidity(message.value.length > limit ? "Сократите сообщение до указанного числа символов." : "");
  file.setCustomValidity(file.files[0]?.size > 10 * 1024 * 1024 ? "Размер файла превышает 10 МБ." : "");
}

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

async function loadJournal() {
  refresh.disabled = true;
  try {
    const response = await fetch("/api/journal", {cache: "no-store"});
    if (!response.ok) throw new Error();
    const {items} = await response.json();
    list.replaceChildren(...items.map((item) => {
      const row = element("li", "");
      const head = element("div", "", "entry-head");
      head.append(
        element("span", item.recipient, "entry-recipient"),
        element("span", statusLabels[item.status] ?? item.status, "badge " + item.status),
      );
      const channel = item.channel === "email" ? "Электронная почта" : "Telegram";
      row.append(head, element("span", channel + " — " + dates.format(new Date(item.time)), "entry-meta"));
      row.append(element("span", item.detail, "entry-detail"));
      return row;
    }));
    journalState.textContent = "Здесь появятся результаты отправки.";
    journalState.hidden = items.length > 0;
    list.hidden = items.length === 0;
  } catch {
    journalState.textContent = "Не удалось загрузить журнал.";
    journalState.hidden = false;
  } finally {
    refresh.disabled = false;
  }
}

form.addEventListener("input", updateForm);
form.addEventListener("change", updateForm);
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  result.textContent = "Отправка…";
  result.className = "";
  result.hidden = false;
  try {
    const response = await fetch("/api/send", {
      method: "POST",
      body: new FormData(form),
      headers: {"X-CSRF-Token": csrf},
    });
    const data = await response.json();
    result.textContent = data.message;
    result.className = response.ok ? "" : "error";
    if (response.ok) {
      message.value = "";
      file.value = "";
      updateForm();
    }
    await loadJournal();
  } catch {
    result.textContent = "Сервер не ответил. Проверьте журнал перед повторной отправкой.";
    result.className = "error";
  } finally {
    submit.disabled = false;
  }
});
refresh.addEventListener("click", loadJournal);
updateForm();
loadJournal();
