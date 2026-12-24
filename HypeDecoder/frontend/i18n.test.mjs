import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import messages from "./src/messages.json" with { type: "json" };

const fields = (text) =>
  [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();
test("Russian and Kazakh translations preserve interpolation tokens", () => {
  for (const [key, translations] of Object.entries(messages)) {
    assert.equal(translations.length, 2, key);
    for (const text of translations) {
      assert.ok(text.trim(), key);
      assert.deepEqual(fields(text), fields(key), key);
    }
  }
});
test("All literal interface translation keys have translations", () => {
  for (const path of readdirSync("src").filter((p) => /\.tsx?$/.test(p))) {
    const source = readFileSync("src/" + path, "utf8");
    for (const [, key] of source.matchAll(/\bt\(\s*"([^"]+)"/g)) {
      assert.ok(Object.hasOwn(messages, key), path + ": " + key);
    }
  }
});
