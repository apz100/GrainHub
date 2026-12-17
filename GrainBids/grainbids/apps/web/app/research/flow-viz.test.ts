import assert from "node:assert/strict";
import { test } from "node:test";
import { groupSum, lastRange, percentChange, sharePercent } from "./flow-viz";

test("flow visualization helpers aggregate only supplied rows", () => {
  assert.deepEqual(
    groupSum(
      [{ port: "Hamilton", kt: 25 }, { port: "Hamilton", kt: 20 }, { port: "Sorel", kt: 20 }],
      (row) => row.port,
      (row) => row.kt,
    ),
    [
      { name: "Hamilton", value: 45, count: 2 },
      { name: "Sorel", value: 20, count: 1 },
    ],
  );
  assert.equal(sharePercent(25, 100), 25);
  assert.equal(sharePercent(25, 0), 0);
  assert.deepEqual(lastRange([1, 2, 3, 4], 2), [3, 4]);
  assert.equal(percentChange(125, 100), 25);
  assert.equal(percentChange(10, 0), null);
});
