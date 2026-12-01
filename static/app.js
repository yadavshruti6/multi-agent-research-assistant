/* Frontend: submits a topic, streams SSE progress, renders the typed result.
   No framework, no CDN — plain JS so the page works offline and on Render. */

const $ = (id) => document.getElementById(id);

let lastResult = null;

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const badge = $("modeBadge");
    if (data.mode === "llm-enhanced") {
      badge.textContent = `✦ LLM-enhanced mode (Gemini ${data.llm_model || ""})`;
      $("modeNote").textContent =
        "A Gemini API key is configured, so the Planner and Summarizer use the LLM for polish. Search is still free (DuckDuckGo + Wikipedia).";
    } else {
      badge.textContent = "● Deterministic mode — no LLM key needed";
      $("modeNote").textContent =
        "Running without an LLM key: research uses free DuckDuckGo + Wikipedia and deterministic extractive summarisation. " +
        "Set GOOGLE_API_KEY (free Gemini tier) to enable the optional LLM polish step.";
    }
  } catch {
    $("modeBadge").textContent = "● Could not reach the API";
  }
}

async function loadExamples() {
  try {
    const res = await fetch("/api/examples");
    const data = await res.json();
    const wrap = $("exampleChips");
    wrap.innerHTML = "";
    data.topics.forEach((topic) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = topic;
      btn.onclick = () => {
        $("topic").value = topic;
        $("researchForm").requestSubmit();
      };
      wrap.appendChild(btn);
    });
  } catch { /* examples are optional */ }
}

function setTimeline(agent, state, detail) {
  document.querySelectorAll("#timeline li").forEach((li) => {
    if (li.dataset.agent === agent) {
      li.classList.remove("active", "done");
      if (state) li.classList.add(state);
      li.querySelector(".status").textContent =
        state === "active" ? "running…" : state === "done" ? "done ✓" : "waiting";
    }
  });
  if (detail) $("progressDetail").textContent = `${agent}: ${detail}`;
}

function resetTimeline() {
  document.querySelectorAll("#timeline li").forEach((li) => {
    li.classList.remove("active", "done");
    li.querySelector(".status").textContent = "waiting";
  });
  $("progressDetail").textContent = "";
}

function renderResult(result) {
  lastResult = result;
  $("metaMode").textContent = `Mode: ${result.mode}${result.llm_used ? " (Gemini)" : " (no LLM key)"}`;
  $("metaTime").textContent = `⏱ ${result.duration_seconds}s · ${result.revisions} revision(s)`;
  $("metaConfidence").textContent = `Critic confidence: ${Math.round(result.critique.confidence * 100)}%`;

  $("planRationale").textContent = result.plan.rationale || "";
  const planList = $("planList");
  planList.innerHTML = "";
  result.plan.sub_questions.forEach((q) => {
    const li = document.createElement("li");
    li.textContent = q;
    planList.appendChild(li);
  });

  $("sourceCount").textContent = `(${result.sources.length} sources)`;
  const sourceList = $("sourceList");
  sourceList.innerHTML = "";
  result.sources.forEach((s) => {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = s.url;
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = `[${s.id}] ${s.title}`;
    const origin = document.createElement("span");
    origin.className = "origin";
    origin.textContent = s.origin;
    const p = document.createElement("p");
    p.textContent = s.snippet || s.url;
    li.append(a, origin, p);
    sourceList.appendChild(li);
  });

  $("summaryText").textContent = result.summary;
  const sections = $("sections");
  sections.innerHTML = "";
  result.sections.forEach((sec) => {
    const h = document.createElement("h3");
    h.textContent = sec.heading;
    const p = document.createElement("p");
    p.textContent = sec.text;
    sections.append(h, p);
  });

  const verdict = result.critique.verdict === "accept" ? "Accepted ✓" : "Revised once";
  $("critiqueText").textContent =
    `Verdict: ${verdict}. Confidence ${Math.round(result.critique.confidence * 100)}%.`;
  const issueList = $("issueList");
  issueList.innerHTML = "";
  (result.critique.issues.length ? result.critique.issues : ["No issues found."]).forEach((issue) => {
    const li = document.createElement("li");
    li.textContent = issue;
    issueList.appendChild(li);
  });

  const openList = $("openQuestions");
  openList.innerHTML = "";
  result.open_questions.forEach((q) => {
    const li = document.createElement("li");
    li.textContent = q;
    openList.appendChild(li);
  });

  $("results").classList.remove("hidden");
}

function toMarkdown(result) {
  const lines = [`# Research: ${result.topic}`, ``, `Mode: ${result.mode}`, ``];
  lines.push(`## Plan`, ...result.plan.sub_questions.map((q) => `- ${q}`), ``);
  lines.push(`## Sources`);
  result.sources.forEach((s) => lines.push(`- [${s.id}] [${s.title}](${s.url})`));
  lines.push(``, `## Summary`, ``, result.summary, ``);
  result.sections.forEach((sec) => lines.push(`### ${sec.heading}`, ``, sec.text, ``));
  lines.push(`## Open questions`, ...result.open_questions.map((q) => `- ${q}`));
  return lines.join("\n");
}

$("researchForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const topic = $("topic").value.trim();
  if (topic.length < 3) return;
  const btn = $("submitBtn");
  btn.disabled = true;
  btn.textContent = "Researching…";
  $("errorCard").classList.add("hidden");
  $("results").classList.add("hidden");
  $("progressCard").classList.remove("hidden");
  resetTimeline();

  try {
    const res = await fetch("/api/research/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topic,
        depth: $("depth").value,
        max_sources: Number($("maxSources").value),
      }),
    });
    if (!res.ok || !res.body) throw new Error(`Server returned ${res.status}`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith("data:")) continue;
        const event = JSON.parse(line.slice(5));
        if (event.type === "progress") {
          setTimeline(event.agent, "active", event.detail);
          // mark earlier agents done
          const order = ["Planner", "Researcher", "Summarizer", "Critic"];
          const idx = order.indexOf(event.agent);
          order.slice(0, idx).forEach((a) => setTimeline(a, "done"));
        } else if (event.type === "result") {
          ["Planner", "Researcher", "Summarizer", "Critic"].forEach((a) => setTimeline(a, "done"));
          renderResult(event.data);
        } else if (event.type === "error") {
          throw new Error(event.detail);
        }
      }
    }
  } catch (err) {
    const card = $("errorCard");
    card.textContent = `Research failed: ${err.message}`;
    card.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Research →";
  }
});

$("copyBtn").addEventListener("click", async () => {
  if (!lastResult) return;
  await navigator.clipboard.writeText(toMarkdown(lastResult));
  $("copyBtn").textContent = "Copied ✓";
  setTimeout(() => { $("copyBtn").textContent = "Copy as Markdown"; }, 2000);
});

$("downloadBtn").addEventListener("click", () => {
  if (!lastResult) return;
  const blob = new Blob([toMarkdown(lastResult)], { type: "text/markdown" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "research-brief.md";
  a.click();
  URL.revokeObjectURL(a.href);
});

loadHealth();
loadExamples();
