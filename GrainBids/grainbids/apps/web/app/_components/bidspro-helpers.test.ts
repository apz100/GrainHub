import assert from "node:assert/strict";
import { test } from "node:test";
import { companyTown, signedBasis } from "./bidspro-helpers";

test("Company – Town dash, never a bare facility dash", () => {
  assert.equal(companyTown({ source_name: "Wanstead", location: "Wyoming" }), "Wanstead – Wyoming");
  assert.equal(companyTown({ source_name: "ADM", location: null }), "ADM");
  assert.equal(companyTown({ source_name: null, location: "Windsor" }), "Windsor");
  assert.equal(companyTown({ source_name: "Wanstead", location: "Wanstead" }), "Wanstead");
});

test("signed basis formatting", () => {
  assert.equal(signedBasis(2.05), "+$2.05 basis");
  assert.equal(signedBasis(-0.45), "−$0.45 basis");
  assert.equal(signedBasis(null), "Basis —");
});
