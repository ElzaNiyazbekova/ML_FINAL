import test from "node:test";
import assert from "node:assert/strict";
import { analytics } from "./src/analytics.ts";

const now = new Date(2026, 11, 24, 12);
const rows = [0, 0, 6, 7, 60].map((age, i) => ({
  created: new Date(2026, 11, 24 - age, 1).toISOString(),
  verdict: i ? "Mixed or Overhyped" : "Worth it",
  version: i ? "v3.2" : "v4",
  product: {
    brand: i ? "Cosrx" : " COSRX ",
    functional_category: "face_serums",
  },
}));
test("Seven local days include repeats, skip the eighth day and keep empty dates", () => {
  const s = analytics(rows, 7, "", now);
  assert.deepEqual(
    s.activity.map((g) => g.rows.length),
    [1, 0, 0, 0, 0, 0, 2],
  );
  assert.equal(s.brands.length, 1);
  assert.equal(s.categories[0].label, "face serums");
  assert.deepEqual(
    s.verdicts.map((g) => g.rows.length),
    [1, 2],
  );
});
test("Version and period filters intersect", () => {
  assert.equal(analytics(rows, 30, "v3.2", now).filtered.length, 3);
  assert.deepEqual(analytics([], 0, "", now).verdicts, []);
});
test("All-time buckets count each analysis exactly once", () => {
  const s = analytics(rows, 0, "", now);
  assert.ok(s.activity.length <= 15);
  assert.equal(s.activity.flatMap((g) => g.rows).length, rows.length);
});
