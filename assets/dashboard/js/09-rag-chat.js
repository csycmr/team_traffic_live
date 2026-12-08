(() => {
  const launcher = document.getElementById("rag-launcher");
  const panel = document.getElementById("rag-panel");
  const close = document.getElementById("rag-close");
  const form = document.getElementById("rag-form");
  const input = document.getElementById("rag-input");
  const messages = document.getElementById("rag-messages");
  const submit = form.querySelector('button[type="submit"]');

  launcher.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    launcher.setAttribute("aria-expanded", String(!panel.hidden));
    if (!panel.hidden) input.focus();
  });

  close.addEventListener("click", () => {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  });

  function addMessage(text, type = "assistant") {
    const message = document.createElement("div");
    message.className = "rag-message " + type;
    message.textContent = text;
    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
    return message;
  }

  function showEvidence(message, evidence) {
    if (!evidence?.length) return;

    const details = document.createElement("details");
    details.className = "rag-evidence";

    const summary = document.createElement("summary");
    summary.textContent = `근거 ${evidence.length}개 보기`;
    details.appendChild(summary);

    evidence.forEach(item => {
      const block = document.createElement("p");
      block.appendChild(document.createTextNode(
        `${item.id || "근거"} · ${item.title || ""}\n` +
        (item.excerpt || item.source_file || "")
      ));

      if (item.url) {
        const link = document.createElement("a");
        link.href = item.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = " 원문 열기";
        block.appendChild(link);
      }

      details.appendChild(block);
    });

    message.appendChild(details);
  }

  const historyKey = "trafficRagChatHistory";

  function readHistory() {
    try {
      const history = JSON.parse(
        sessionStorage.getItem(historyKey) || "[]"
      );
      return Array.isArray(history) ? history : [];
    } catch {
      return [];
    }
  }

  function saveExchange(question, answer, evidence = [], resolvedQuestion = question) {
    try {
      const history = readHistory();
      history.push({ question, answer, evidence, resolvedQuestion });
      sessionStorage.setItem(
        historyKey,
        JSON.stringify(history.slice(-30))
      );
    } catch {
      // 저장 실패 시에도 채팅은 계속 사용 가능
    }
  }

  function restoreHistory() {
    for (const item of readHistory()) {
      if (!item || typeof item.question !== "string"
          || typeof item.answer !== "string") continue;

      addMessage(item.question, "user");
      const reply = addMessage(item.answer);
      showEvidence(
        reply,
        Array.isArray(item.evidence) ? item.evidence : []
      );
    }
  }

  restoreHistory();

  form.addEventListener("submit", async event => {
    event.preventDefault();

    const question = input.value.trim();
    if (!question || submit.disabled) return;

    addMessage(question, "user");
    input.value = "";
    submit.disabled = true;

    const reply = addMessage("근거를 검색하고 있습니다.");

    try {
      const response = await fetch("/api/rag/ask", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ question, history: readHistory().slice(-3).map(({ question, resolvedQuestion }) => ({ question, resolvedQuestion })) })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || "요청에 실패했습니다.");
      }

      reply.textContent = data.answer || "답변이 없습니다.";
      showEvidence(reply, data.evidence);

      saveExchange(
        question,
        data.answer || "답변이 없습니다.",
        data.evidence,
        data.resolved_question || question
      );

    } catch (error) {
      reply.textContent = "오류: " + error.message;
    } finally {
      submit.disabled = false;
      input.focus();
      messages.scrollTop = messages.scrollHeight;
    }
  });
})();
