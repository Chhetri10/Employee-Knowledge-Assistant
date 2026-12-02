interface Answer {
  answer: string;
  source: { id: string; title: string } | null;
  outcome: "semantic_cache" | "knowledge_base" | "unanswered";
  cache_similarity: number | null;
}

interface Stats {
  total_questions: number;
  cache_hits: number;
  knowledge_base_answers: number;
  unanswered: number;
  cache_entries: number;
  cache_hit_rate: number;
}

const form = document.querySelector<HTMLFormElement>("#ask-form")!;
const question = document.querySelector<HTMLInputElement>("#question")!;
const submit = document.querySelector<HTMLButtonElement>("#submit")!;
const refresh = document.querySelector<HTMLButtonElement>("#refresh")!;
const result = document.querySelector<HTMLElement>("#result")!;
const answer = document.querySelector<HTMLElement>("#answer")!;
const source = document.querySelector<HTMLElement>("#source")!;
const statsStatus = document.querySelector<HTMLElement>("#stats-status")!;
const percent = new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: 1 });
const statKeys = [
  "total_questions", "cache_hits", "knowledge_base_answers",
  "unanswered", "cache_entries", "cache_hit_rate",
] as const satisfies readonly (keyof Stats)[];
let statsRequest = 0;

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    throw new Error(`Request failed (HTTP ${response.status}).`);
  }
  return response.json() as Promise<T>;
}

async function loadStats(): Promise<void> {
  const currentRequest = ++statsRequest;
  refresh.disabled = true;
  try {
    const stats = await request<Stats>("/api/stats");
    if (currentRequest !== statsRequest) return;
    for (const key of statKeys) {
      const value = stats[key];
      document.getElementById(key)!.textContent =
        key === "cache_hit_rate" ? percent.format(value) : String(value);
    }
    statsStatus.textContent = "";
  } catch {
    if (currentRequest === statsRequest) {
      statsStatus.textContent = "Statistics are unavailable. Try refreshing.";
    }
  } finally {
    if (currentRequest === statsRequest) refresh.disabled = false;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (submit.disabled) return;
  if (!text) {
    result.hidden = false;
    answer.textContent = "Enter a question about a company policy.";
    source.textContent = "";
    question.focus();
    return;
  }
  submit.disabled = true;
  result.hidden = false;
  answer.textContent = "Searching company policies…";
  source.textContent = "";
  try {
    const response = await request<Answer>("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });
    answer.textContent = response.answer;
    if (response.source) {
      const method = response.outcome === "semantic_cache"
        ? `Semantic cache (${percent.format(response.cache_similarity ?? 0)} similarity)`
        : "Knowledge base";
      source.textContent = `${response.source.title} · ${method}`;
    }
    await loadStats();
  } catch {
    answer.textContent = "The assistant couldn't complete the request. Try again.";
  } finally {
    submit.disabled = false;
  }
});

for (const button of document.querySelectorAll<HTMLButtonElement>("[data-question]")) {
  button.addEventListener("click", () => {
    question.value = button.dataset.question ?? "";
    question.focus();
  });
}

refresh.addEventListener("click", () => void loadStats());
void loadStats();

