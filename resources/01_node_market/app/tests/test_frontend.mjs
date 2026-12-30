// Tests for the plain logic in static/app.js (search, dates, the When labels), without a browser.
//   node --test tests/test_frontend.mjs
// The page code needs a browser, so only the helper functions are taken out of app.js and run here.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../static/app.js", import.meta.url), "utf8");
const pick = re => { const m = src.match(re); assert.ok(m, "not found in app.js: " + re); return m[0]; };
const code = [
  pick(/const esc = [^\n]+/), pick(/const fmtDate = [^\n]+/), pick(/const FREQS = [^\n]+/), pick(/const fmtDT = [^\n]+/),
  pick(/function whenText\([\s\S]+?\n}/), pick(/function searchRegs\([\s\S]+?\n}/), pick(/function hl\([\s\S]+?\n}/),
].join("\n");
const { esc, fmtDate, fmtDT, whenText, searchRegs, hl } =
  new Function(code + "\nreturn { esc, fmtDate, fmtDT, whenText, searchRegs, hl };")();
const finds = (q, text) => searchRegs(q).every(r => new RegExp(r.source, r.flags).test(text));

test("search: short words like AI only match whole words", () => {
  assert.ok(finds("AI", "Monthly Mentorship AI agents"));
  assert.ok(finds("ai", "AI-driven lessons"));
  assert.ok(!finds("AI", "training"));
  assert.ok(!finds("AI", "send an email"));
  assert.ok(!finds("AI", "he said"));
});
test("search: longer words also find longer forms; all words must be found", () => {
  assert.ok(finds("mentor", "Monthly mentorship"));
  assert.ok(finds("lnbits node", "How to run your LNbits node"));
  assert.ok(!finds("lnbits wallet", "How to run your LNbits node"));
  assert.ok(finds("", "anything"));
});
test("search: special characters do not break the search", () => {
  assert.doesNotThrow(() => searchRegs("c++ (test) [x]"));
});
test("highlight marks hits and escapes HTML", () => {
  assert.equal(hl("AI agents", searchRegs("ai")), "<mark>AI</mark> agents");
  assert.equal(hl("<b>AI</b>", searchRegs("zzz")), "&lt;b&gt;AI&lt;/b&gt;");
  assert.equal(esc(`"'&`), "&quot;&#39;&amp;");
});
test("dates", () => {
  assert.equal(fmtDate("2026-10-29"), "29-Oct-2026");
  assert.equal(fmtDate(""), "");
  assert.equal(fmtDT("2026-11-05T18:00"), "05-Nov-2026 18:00");
  assert.equal(fmtDT("2026-11-05T00:00"), "05-Nov-2026");       // a date alone shows without a time
  assert.equal(fmtDT("2027-03-31T23:59"), "31-Mar-2027");
});
test("when labels", () => {
  assert.deepEqual(whenText("Once", "", ""), []);
  assert.deepEqual(whenText("Monthly", "2026-11-01T00:00", ""), ["↻ Monthly", "from 01-Nov-2026"]);
  assert.deepEqual(whenText("Once", "", "2026-11-15T23:59"), ["until 15-Nov-2026"]);
  assert.deepEqual(whenText("Weekly", "2026-11-01T00:00", "2026-11-15T23:59"), ["↻ Weekly", "01-Nov-2026 → 15-Nov-2026"]);
});
