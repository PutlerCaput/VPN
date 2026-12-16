import { test } from "node:test";
import assert from "node:assert/strict";
import { probe, runDiagnostics, formatDiagnostics } from "./diagnostics.mjs";

test("probe reports ok and status for a 200 response", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response("ok", { status: 200 });
  try {
    const r = await probe("https://example.test/x");
    assert.equal(r.ok, true);
    assert.equal(r.status, 200);
    assert.equal(typeof r.ms, "number");
  } finally {
    globalThis.fetch = original;
  }
});

test("probe reports failure and status for a 500", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response("", { status: 500 });
  try {
    const r = await probe("https://example.test/x");
    assert.equal(r.ok, false);
    assert.equal(r.status, 500);
  } finally {
    globalThis.fetch = original;
  }
});

test("probe reports a timeout as error=AbortError", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async (_url, options) => {
    const signal = options && options.signal;
    return new Promise((_resolve, reject) => {
      signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
  };
  try {
    const r = await probe("https://example.test/x", { timeoutMs: 1 });
    assert.equal(r.ok, false);
    assert.equal(r.error, "AbortError");
  } finally {
    globalThis.fetch = original;
  }
});

test("runDiagnostics returns site and external checks, plus subscription when given", async () => {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    return new Response("{}", { status: 200 });
  };
  try {
    const report = await runDiagnostics({ subscriptionUrl: "https://sub.example/link" });
    const ids = report.map((c) => c.id);
    assert.deepEqual(ids, ["subscription", "site", "external"]);
    assert.ok(calls.some((u) => u.includes("sub.example/link")));
    assert.ok(calls.some((u) => u.includes("cyberdefency.com/releases/latest.json")));
    assert.ok(calls.some((u) => u.includes("api.ipify.org")));
  } finally {
    globalThis.fetch = original;
  }
});

test("formatDiagnostics renders a readable block", () => {
  const text = formatDiagnostics([
    { id: "site", label: "Сайт", ok: true, detail: "12 мс" },
    { id: "external", label: "Внешний", ok: false, detail: "таймаут" },
  ]);
  assert.match(text, /Сайт: 12 мс/);
  assert.match(text, /Внешний: таймаут/);
});
