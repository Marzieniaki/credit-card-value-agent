// Piggy Bank: the page.
// Safety rule: text from the server (the person's or Claude's) is only ever placed with
// textContent / createElement, never parsed as HTML. The page does no arithmetic on money.
"use strict";

const $ = (id) => document.getElementById(id);
const GENERIC_ERROR = "Something went wrong on our side. Please try again.";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const VERDICTS = {
  worth_it: "Worth it",
  not_worth_it: "Not worth it",
  depends: "It depends",
  worth_it_if_paid_in_full: "Worth it if you pay your balance in full each month",
};
const BASIS = { user_given: "You told us", card_term: "Card terms", assumption: "Assumption" };

const state = { sessionId: null, busy: false, resultShown: false, cards: [], controller: null };

// --- small helpers --------------------------------------------------------------------------

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

function show(node, visible) {
  node.hidden = !visible;
}

// "1771.09" -> "$1,771.09"; "-120.00" -> "−$120.00". String operations only.
function formatMoney(value) {
  const s = String(value);
  const negative = s.startsWith("-");
  const [whole, cents] = (negative ? s.slice(1) : s).split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return (negative ? "−" : "") + "$" + grouped + (cents === undefined ? "" : "." + cents);
}

function formatRange(r) {
  return r.low === r.high ? formatMoney(r.low) : `${formatMoney(r.low)} to ${formatMoney(r.high)}`;
}

// "2026-12-11" -> "Dec 11, 2026"
function formatDate(iso) {
  const [y, m, d] = iso.split("-");
  return `${MONTHS[Number(m) - 1]} ${Number(d)}, ${y}`;
}

// The light Markdown Claude writes: paragraphs, **bold**, "- " bullets, "> " quotes.
// Everything else stays plain text. Links are never made clickable.
function inline(textValue) {
  const frag = document.createDocumentFragment();
  const parts = textValue.split(/\*\*(.+?)\*\*/g);
  parts.forEach((part, i) => {
    if (part === "") return;
    frag.append(i % 2 === 1 ? el("strong", {}, part) : document.createTextNode(part));
  });
  return frag;
}

function renderMarkdown(textValue) {
  const frag = document.createDocumentFragment();
  const blocks = textValue.replace(/\r\n/g, "\n").split(/\n\s*\n/);
  for (const block of blocks) {
    const lines = block.split("\n").filter((line) => line.trim() !== "");
    if (lines.length === 0) continue;
    if (lines.every((line) => /^\s*[-*] /.test(line))) {
      const list = el("ul");
      for (const line of lines) list.append(el("li", {}, inline(line.replace(/^\s*[-*] /, ""))));
      frag.append(list);
    } else if (lines.every((line) => /^\s*>/.test(line))) {
      const quote = el("blockquote");
      quote.append(inline(lines.map((line) => line.replace(/^\s*>\s?/, "")).join(" ")));
      frag.append(quote);
    } else {
      const p = el("p");
      lines.forEach((line, i) => {
        if (i > 0) p.append(el("br"));
        p.append(inline(line));
      });
      frag.append(p);
    }
  }
  return frag;
}

async function readError(response) {
  try {
    const body = await response.json();
    return typeof body.detail === "string" ? body.detail : GENERIC_ERROR;
  } catch {
    return GENERIC_ERROR;
  }
}

// --- 1. cards -------------------------------------------------------------------------------

async function loadCards() {
  const list = $("card-list");
  try {
    const response = await fetch("/api/cards");
    if (!response.ok) throw new Error("cards");
    state.cards = await response.json();
  } catch {
    list.replaceChildren(el("p", { class: "error" }, "The cards could not be loaded. Please reload the page."));
    return;
  }
  list.replaceChildren();
  state.cards.forEach((card, i) => {
    const id = `card-${i}`;
    const input = el("input", { type: "radio", name: "card", id, value: card.id });
    const stale = card.freshness === "stale";
    if (stale) input.disabled = true;
    const [amount, period] = card.fee.split(" ");
    const label = el(
      "label",
      { for: id },
      el("span", { class: "card-name" }, card.name),
      el("span", { class: "card-meta" }, ` · ${formatMoney(amount)} ${period} fee · terms checked ${formatDate(card.last_verified)}`),
    );
    if (stale) label.append(el("span", { class: "card-note" }, " Terms too old to give a verdict."));
    if (card.freshness === "aging") {
      label.append(el("span", { class: "card-note" }, ` Terms last checked on ${formatDate(card.last_verified)}; they may have changed.`));
    }
    list.append(el("div", { class: "card-option" }, input, label));
  });
}

async function startCheck(event) {
  event.preventDefault();
  const chosen = document.querySelector('input[name="card"]:checked');
  const error = $("card-error");
  if (!chosen) {
    error.textContent = "Please pick a card first.";
    show(error, true);
    return;
  }
  show(error, false);
  $("start-button").disabled = true;
  let body;
  try {
    const response = await fetch("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ card_id: chosen.value }),
    });
    if (!response.ok) {
      error.textContent = await readError(response);
      show(error, true);
      return;
    }
    body = await response.json();
  } catch {
    error.textContent = GENERIC_ERROR;
    show(error, true);
    return;
  } finally {
    $("start-button").disabled = false;
  }
  state.sessionId = body.session_id;
  state.resultShown = false;
  $("chosen-card").textContent = `Checking: ${body.card.name}`;
  show($("cards-section"), false);
  show($("chat-section"), true);
  show($("start-over"), true);
  $("message").focus();
  addBubble("agent").append(el("p", {}, body.intro));
  await sendMessage(body.opening);
}

// --- card requests ----------------------------------------------------------------------------

const REQUEST_THANKS = "Thanks! New cards are usually added within a week. Check back then.";

// The form appears only once the bank list has loaded: requests are an add-on, so if they
// can't work the card list and the check carry on as before.
async function loadBanks() {
  let banks;
  try {
    const response = await fetch("/api/banks");
    if (!response.ok) return;
    banks = await response.json();
  } catch {
    return;
  }
  const select = $("request-bank");
  for (const bank of banks) select.append(el("option", { value: bank }, bank));
  show($("request-box"), true);
}

function onBankChange() {
  show($("request-other-row"), $("request-bank").value === "Other");
}

async function requestCard(event) {
  event.preventDefault();
  const error = $("request-error");
  show(error, false);
  $("request-button").disabled = true;
  try {
    const response = await fetch("/api/card-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bank: $("request-bank").value,
        bank_other: $("request-bank-other").value,
        card: $("request-card").value,
      }),
    });
    if (!response.ok) {
      error.textContent = await readError(response);
      show(error, true);
      return;
    }
  } catch {
    error.textContent = GENERIC_ERROR;
    show(error, true);
    return;
  } finally {
    $("request-button").disabled = false;
  }
  show($("request-form"), false);
  const thanks = $("request-thanks");
  thanks.textContent = REQUEST_THANKS;
  show(thanks, true);
  thanks.focus();
}

// --- 2. chat --------------------------------------------------------------------------------

function addBubble(who, textValue) {
  const bubble = el("div", { class: `bubble ${who}` }, el("span", { class: "who" }, who === "user" ? "You" : "Piggy Bank"));
  const body = el("div");
  if (who === "user") body.append(el("p", {}, textValue));
  bubble.append(body);
  $("chat-log").append(bubble);
  return body;
}

function setBusy(busy) {
  state.busy = busy;
  $("send-button").disabled = busy;
  $("message").placeholder = busy ? "Piggy Bank is replying…" : "Type your answer…";
}

function showChatError(message) {
  const error = $("chat-error");
  error.textContent = message;
  show(error, Boolean(message));
}

function parseEvents(buffer) {
  // Returns [events, rest]: complete "event:/data:" blocks and the unfinished tail.
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop();
  const events = [];
  for (const block of blocks) {
    let name = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
    }
    if (data.length) events.push([name, JSON.parse(data.join("\n"))]);
  }
  return [events, rest];
}

async function sendMessage(textValue) {
  if (state.busy || !state.sessionId) return;
  // This reply belongs to this check: after Start over it must not touch the new one.
  const sid = state.sessionId;
  const controller = new AbortController();
  state.controller = controller;
  const current = () => state.sessionId === sid;
  showChatError("");
  addBubble("user", textValue);
  setBusy(true);
  const reply = addBubble("agent", "");
  let replyText = "";
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(state.sessionId)}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ text: textValue }),
      signal: controller.signal,
    });
    if (!response.ok) {
      reply.parentElement.remove();
      showChatError(await readError(response));
      return;
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done || !current()) break;
      buffer += decoder.decode(value, { stream: true });
      const [events, rest] = parseEvents(buffer);
      buffer = rest;
      for (const [name, data] of events) {
        if (!current()) break;
        if (name === "text") {
          replyText += data.text;
          reply.replaceChildren(renderMarkdown(replyText));
        } else if (name === "error") {
          showChatError(data.detail);
        } else if (name === "done") {
          $("announce").textContent = replyText;
          const left = $("messages-left");
          left.textContent = data.messages_left === 1 ? "1 message left in this check." : `${data.messages_left} messages left in this check.`;
          show(left, data.messages_left <= 5);
          if (data.finished && !state.resultShown) await loadResult(sid);
        }
      }
    }
  } catch {
    if (current()) showChatError(GENERIC_ERROR);
  } finally {
    if (replyText === "" && reply.isConnected) reply.parentElement.remove();
    if (state.controller === controller) {
      state.controller = null;
      setBusy(false);
    }
  }
}

function onMessageSubmit(event) {
  event.preventDefault();
  const input = $("message");
  const textValue = input.value.trim();
  if (!textValue || state.busy) return;
  input.value = "";
  if (textValue.toLowerCase() === "restart") {
    startOver();
    return;
  }
  sendMessage(textValue);
}

async function startOver() {
  if (!window.confirm("Start a new check? Your answers so far will be lost.")) return;
  if (state.controller) state.controller.abort();
  state.controller = null;
  setBusy(false);
  if (state.sessionId) {
    try {
      await fetch(`/api/sessions/${encodeURIComponent(state.sessionId)}`, { method: "DELETE" });
    } catch {
      // The conversation expires on its own; nothing else to do.
    }
  }
  state.sessionId = null;
  state.resultShown = false;
  $("chat-log").replaceChildren();
  $("announce").textContent = "";
  showChatError("");
  show($("messages-left"), false);
  $("result-section").replaceChildren();
  show($("result-section"), false);
  show($("chat-section"), false);
  show($("start-over"), false);
  show($("cards-section"), true);
  $("cards-heading").setAttribute("tabindex", "-1");
  $("cards-heading").focus();
}

// --- 3. result ------------------------------------------------------------------------------

async function loadResult(sid) {
  let result;
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(sid)}/result`);
    if (!response.ok) {
      showChatError(await readError(response));
      return;
    }
    result = await response.json();
  } catch {
    if (state.sessionId === sid) showChatError("The result could not be loaded. Send any message to try again.");
    return;
  }
  if (state.sessionId !== sid) return;
  const section = $("result-section");
  section.replaceChildren(buildResult(result));
  show(section, true);
  state.resultShown = true; // only once it is really on the page, so a failed load is retried
  const heading = $("result-heading");
  heading.focus();
  heading.scrollIntoView({ behavior: "smooth", block: "start" });
}

function rangeLine(label, r, suffix) {
  return el("p", {}, `${label}: `, el("strong", {}, `${formatMoney(r.low)} to ${formatMoney(r.high)}`), `${suffix} (most likely ${formatMoney(r.mid)})`);
}

function buildTable(breakdown) {
  const table = el("table");
  table.append(el("caption", {}, "How the figures add up"));
  table.append(
    el("thead", {}, el("tr", {},
      el("th", { scope: "col" }, "Item"),
      el("th", { scope: "col", class: "amount" }, "Year 1"),
      el("th", { scope: "col", class: "amount" }, "Year 2 and later"),
      el("th", { scope: "col" }, "Based on"),
    )),
  );
  const body = el("tbody");
  for (const line of breakdown.lines) {
    const basis = el("td", {}, BASIS[line.basis] || line.basis);
    if (line.note) basis.append(el("span", { class: "basis-note" }, line.note));
    const label = el("th", { scope: "row" }, line.label);
    if (line.working) label.append(el("span", { class: "working" }, line.working));
    body.append(el("tr", {},
      label,
      el("td", { class: "amount" }, formatRange(line.year1)),
      el("td", { class: "amount" }, formatRange(line.year2_plus)),
      basis,
    ));
  }
  table.append(body);
  table.append(el("tfoot", {}, el("tr", {},
    el("th", { scope: "row" }, "Total"),
    el("td", { class: "amount" }, formatRange(breakdown.year1)),
    el("td", { class: "amount" }, formatRange(breakdown.year2_plus)),
    el("td", {}, ""),
  )));
  return el("div", { class: "table-scroll" }, table);
}

function breakEven(be) {
  const said = (v) => (v === null ? "never pays for itself with your spending mix" : `${formatMoney(v)} a month`);
  if (be.low !== null && be.low === be.mid && be.mid === be.high) {
    return el("p", {}, `The card pays for itself once you spend about ${formatMoney(be.mid)} a month.`);
  }
  if (be.low === null && be.mid === null && be.high === null) {
    return el("p", {}, "With your spending mix, the card never pays for itself.");
  }
  return el("div", {},
    el("p", {}, "The monthly spending at which the card pays for itself depends on what your points are worth:"),
    el("ul", {},
      el("li", {}, `If your points are worth little: ${said(be.low)}`),
      el("li", {}, `At a typical point value: ${said(be.mid)}`),
      el("li", {}, `If your points are worth a lot: ${said(be.high)}`),
    ),
  );
}

// The "why" summary: built by the server from the table, shown first. Text only, no maths here.
function buildSummary(summary) {
  const card = el("div", { class: "summary-card", role: "group", "aria-labelledby": "summary-heading" });
  card.append(el("h3", { id: "summary-heading" }, summary.title));
  const lines = el("ul", { class: "summary-lines" });
  for (const line of summary.lines) {
    const tone = line.amount.startsWith("-") ? "cost" : "gain";
    const item = el("li", {}, el("div", { class: "summary-row" },
      el("span", {}, line.label),
      el("span", { class: `amount ${tone}` }, `${line.amount_text} / year`),
    ));
    if (line.working) item.append(el("span", { class: "summary-working" }, line.working));
    lines.append(item);
  }
  card.append(lines);
  card.append(el("p", { class: "summary-total" },
    el("span", {}, summary.total_label),
    el("span", {}, `${summary.total_text} / year`),
  ));
  const sum = [summary.sum_text ? `${summary.sum_text}.` : "", summary.year1_note].filter(Boolean).join(" ");
  if (sum) card.append(el("p", { class: "summary-sum" }, sum));
  return card;
}

function buildResult(result) {
  const frag = document.createDocumentFragment();
  frag.append(el("h2", { id: "result-heading", tabindex: "-1" }, `3. Your result: ${VERDICTS[result.verdict] || result.verdict}`));
  for (const warning of result.warnings) frag.append(el("p", { class: "warning" }, warning));
  if (result.worst_case_with_balance !== undefined) {
    frag.append(el("p", { class: "warning" }, `If you carry a balance, the worst case is ${formatMoney(result.worst_case_with_balance)} a year.`));
  }
  if (result.summary) frag.append(buildSummary(result.summary));
  frag.append(el("div", { class: "ranges" },
    rangeLine("Year 1", result.ranges.year1, ""),
    rangeLine("Year 2 and later", result.ranges.year2_plus, " a year"),
  ));
  const breakdown = result.breakdown;
  frag.append(buildTable(breakdown));
  frag.append(el("p", {}, result.table_note));
  frag.append(el("h3", {}, "Break-even"), breakEven(breakdown.break_even));
  frag.append(
    el("h3", {}, "Without perks"),
    el("p", {}, `Without counting any perks, year 2 and later: ${formatRange(breakdown.value_without_perks)} a year.`),
  );
  const assumptions = el("ul");
  for (const a of result.assumptions) assumptions.append(el("li", {}, a));
  frag.append(el("h3", {}, "Assumptions"), assumptions);
  const sources = el("ul");
  for (const url of result.sources) {
    sources.append(el("li", {}, url.startsWith("https://") ? el("a", { href: url, rel: "noopener noreferrer" }, url) : url));
  }
  frag.append(el("h3", {}, "Sources"), el("p", {}, `Card terms last checked on ${formatDate(result.last_verified)}.`), sources);
  frag.append(el("p", {}, result.baseline));
  frag.append(el("p", { class: "disclaimer" }, result.disclaimer));
  return frag;
}

// --- start ----------------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
  $("card-form").addEventListener("submit", startCheck);
  $("message-form").addEventListener("submit", onMessageSubmit);
  $("start-over").addEventListener("click", startOver);
  $("request-form").addEventListener("submit", requestCard);
  $("request-bank").addEventListener("change", onBankChange);
  loadCards();
  loadBanks();
});
