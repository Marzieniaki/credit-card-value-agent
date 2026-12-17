// Runs app.js in Node with a stand-in DOM and a scripted fetch, for one named scenario.
// Prints one JSON object with what the page did. Used by tests/web/test_w_page_js.py.
import fs from "fs";

const appPath = new URL("../../../src/ccva/web/static/app.js", import.meta.url);
const src = fs.readFileSync(appPath, "utf8");

class El {
  constructor(tag) {
    Object.assign(this, { tag, children: [], attrs: {}, hidden: false, parentElement: null, _text: "", disabled: false, value: "" });
  }
  append(...cs) {
    for (const c of cs) {
      const list = c.tag === "#frag" ? c.children : [c];
      for (const k of list) { k.parentElement = this; this.children.push(k); }
    }
  }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter((x) => x !== this); this.parentElement = null; }
  get isConnected() { let n = this; while (n.parentElement) n = n.parentElement; return n.isRoot === true; }
  setAttribute(k, v) { this.attrs[k] = v; }
  focus() {}
  scrollIntoView() {}
  set textContent(v) { this._text = v; this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set className(v) { this.attrs.class = v; }
}

const root = new El("body");
root.isRoot = true;
const ids = {};
for (const id of ["chat-log", "announce", "chat-error", "messages-left", "result-section", "chat-section",
  "start-over", "cards-section", "cards-heading", "message", "send-button", "start-button", "card-error",
  "chosen-card", "card-list", "card-form", "message-form", "result-heading"]) {
  ids[id] = new El("div");
  root.append(ids[id]);
}
// as in index.html: these start hidden
for (const id of ["chat-section", "result-section", "start-over", "messages-left", "chat-error", "card-error"]) {
  ids[id].hidden = true;
}
globalThis.document = {
  getElementById: (id) => ids[id],
  createElement: (t) => new El(t),
  createTextNode: (t) => { const n = new El("#text"); n._text = t; return n; },
  createDocumentFragment: () => new El("#frag"),
  querySelector: () => ({ value: "rbc_avion_visa_infinite" }),
  addEventListener() {},
};
globalThis.window = { confirm: () => true };

const enc = new TextEncoder();
const requests = [];
const sse = (...events) => events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");

// A readable body from a list of chunks; a chunk may be a promise (released later).
function body(chunks, signal) {
  let i = 0;
  return {
    getReader: () => ({
      read: async () => {
        if (signal?.aborted) throw new DOMException("aborted", "AbortError");
        if (i >= chunks.length) return { done: true };
        const chunk = await chunks[i++];
        if (signal?.aborted) throw new DOMException("aborted", "AbortError");
        return { value: enc.encode(chunk), done: false };
      },
    }),
  };
}

const RESULT = {
  verdict: "worth_it", warnings: [], ranges: { year1: { low: "1", mid: "2", high: "3" }, year2_plus: { low: "1", mid: "2", high: "3" } },
  breakdown: { lines: [], year1: { low: "1", mid: "1", high: "1" }, year2_plus: { low: "1", mid: "1", high: "1" },
    break_even: { low: "1.00", mid: "1.00", high: "1.00" }, value_without_perks: { low: "0", mid: "0", high: "0" } },
  assumptions: [], sources: [], last_verified: "2026-12-11", baseline: "B", table_note: "N", disclaimer: "D",
};

const scenarios = {
  // Start over while the first reply is still streaming, then start a new check.
  async startover_mid_reply(T) {
    let release;
    const held = new Promise((r) => { release = r; });
    let starts = 0;
    globalThis.fetch = async (url, opts = {}) => {
      requests.push(`${opts.method || "GET"} ${url}`);
      if (url === "/api/sessions") { starts += 1; return { ok: true, json: async () => ({ session_id: `S${starts}`, card: { name: "Avion" }, opening: "OPENING" }) }; }
      if (url.includes("S1/messages")) {
        return { ok: true, body: body([sse(["text", { text: "old reply" }]), held.then(() => sse(["done", { finished: true, messages_left: 3 }]))], opts.signal) };
      }
      if (url.includes("/messages")) return { ok: true, body: body([sse(["text", { text: "new first question" }], ["done", { finished: false, messages_left: 19 }])], opts.signal) };
      return { ok: true, status: 204, json: async () => ({}) };
    };
    const ev = { preventDefault() {} };
    const first = T.startCheck(ev);
    await new Promise((r) => setTimeout(r, 20));
    await T.startOver();
    await T.startCheck(ev);
    release();
    await first.catch(() => {});
    await new Promise((r) => setTimeout(r, 20));
    return {
      busy: T.state.busy,
      requests,
      chat: ids["chat-log"].textContent,
      messages_left_hidden: ids["messages-left"].hidden,
      result_shown: !ids["result-section"].hidden,
    };
  },

  // The first result fetch fails (network blip); the next finished reply must load it.
  async result_retry(T) {
    let resultCalls = 0;
    globalThis.fetch = async (url, opts = {}) => {
      requests.push(`${opts.method || "GET"} ${url}`);
      if (url === "/api/sessions") return { ok: true, json: async () => ({ session_id: "S1", card: { name: "Avion" }, opening: "OPENING" }) };
      if (url.endsWith("/result")) {
        resultCalls += 1;
        if (resultCalls === 1) throw new TypeError("network down");
        return { ok: true, json: async () => RESULT };
      }
      return { ok: true, body: body([sse(["text", { text: "ok" }], ["done", { finished: true, messages_left: 18 }])], opts.signal) };
    };
    await T.startCheck({ preventDefault() {} });
    await T.sendMessage("why?");
    return { result_calls: resultCalls, result_shown: !ids["result-section"].hidden };
  },
};

const name = process.argv[2];
eval(src + "\nglobalThis.T = { startCheck, startOver, sendMessage, state };");
const out = await scenarios[name](globalThis.T);
console.log(JSON.stringify(out));
