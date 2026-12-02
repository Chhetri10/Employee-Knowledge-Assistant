"use strict";
const form = document.querySelector("#ask-form");
const question = document.querySelector("#question");
const submit = document.querySelector("#submit");
const refresh = document.querySelector("#refresh");
const result = document.querySelector("#result");
const answer = document.querySelector("#answer");
const source = document.querySelector("#source");
const statsStatus = document.querySelector("#stats-status");
const percent = new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: 1 });
const statKeys = [
    "total_questions", "cache_hits", "knowledge_base_answers",
    "unanswered", "cache_entries", "cache_hit_rate",
];
let statsRequest = 0;
async function request(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
        throw new Error(`Request failed (HTTP ${response.status}).`);
    }
    return response.json();
}
async function loadStats() {
    const currentRequest = ++statsRequest;
    refresh.disabled = true;
    try {
        const stats = await request("/api/stats");
        if (currentRequest !== statsRequest)
            return;
        for (const key of statKeys) {
            const value = stats[key];
            document.getElementById(key).textContent =
                key === "cache_hit_rate" ? percent.format(value) : String(value);
        }
        statsStatus.textContent = "";
    }
    catch {
        if (currentRequest === statsRequest) {
            statsStatus.textContent = "Statistics are unavailable. Try refreshing.";
        }
    }
    finally {
        if (currentRequest === statsRequest)
            refresh.disabled = false;
    }
}
form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = question.value.trim();
    if (submit.disabled)
        return;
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
        const response = await request("/api/ask", {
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
    }
    catch {
        answer.textContent = "The assistant couldn't complete the request. Try again.";
    }
    finally {
        submit.disabled = false;
    }
});
for (const button of document.querySelectorAll("[data-question]")) {
    button.addEventListener("click", () => {
        question.value = button.dataset.question ?? "";
        question.focus();
    });
}
refresh.addEventListener("click", () => void loadStats());
void loadStats();
