const topicSelect = document.getElementById("topicSelect");
const topicInput = document.getElementById("topicInput");
const runButton = document.getElementById("runButton");
const statusEl = document.getElementById("status");
const logsEl = document.getElementById("logs");

function setStatus(value) {
  statusEl.className = "status " + value.replace(" ", "-");
  statusEl.textContent = value;
}

async function loadTopics() {
  try {
    const response = await fetch("/api/topics");
    const data = await response.json();
    topicSelect.innerHTML = '<option value="">Choose a topic</option>';

    for (const topic of data.topics) {
      const option = document.createElement("option");
      option.value = topic.id;
      option.textContent = `${topic.id} [${topic.status}] ${topic.title || ""}`.trim();
      topicSelect.appendChild(option);
    }
  } catch (error) {
    topicSelect.innerHTML = '<option value="">Could not load topics</option>';
    logsEl.textContent = String(error);
    setStatus("error");
  }
}

runButton.addEventListener("click", async () => {
  const typedTopic = topicInput.value.trim();
  const selectedTopic = topicSelect.value.trim();
  const topic = typedTopic || selectedTopic;
  const mode = document.querySelector('input[name="mode"]:checked').value;

  if (!topic) {
    logsEl.textContent = "Choose or type a topic first.";
    setStatus("error");
    return;
  }

  runButton.disabled = true;
  setStatus("running");
  logsEl.textContent = "Running...";

  try {
    const response = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "run", topic, mode })
    });
    const result = await response.json();
    logsEl.textContent = [
      "$ " + result.command,
      "",
      result.output || "(no output)"
    ].join("\n");
    setStatus(result.success ? "success" : "error");
  } catch (error) {
    logsEl.textContent = String(error);
    setStatus("error");
  } finally {
    runButton.disabled = false;
  }
});

loadTopics();
