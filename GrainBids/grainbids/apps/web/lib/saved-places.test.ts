import assert from "node:assert/strict";
import { test } from "node:test";
import {
  isWatched,
  parseSavedLocations,
  parseWatchlist,
  removeSavedLocation,
  toggleWatchItem,
  upsertSavedLocation,
  type SavedLocation,
} from "./saved-places";

const winchester: SavedLocation = {
  id: "a", name: "Winchester", lat: 45.09, lng: -75.35,
  label: "Winchester, ON", radiusKm: 60, commodities: ["corn", "soybean"],
};

test("saved locations parse, validate, clamp radius", () => {
  assert.deepEqual(parseSavedLocations(null), []);
  assert.deepEqual(parseSavedLocations("not json"), []);
  const parsed = parseSavedLocations(JSON.stringify([
    winchester,
    { lat: 999, lng: 0, label: "bad" },
    { lat: 43, lng: -81, label: "London, ON", radiusKm: 9999 },
  ]));
  assert.equal(parsed.length, 2);
  assert.equal(parsed[1].radiusKm, 500);
  assert.equal(parsed[1].name, "London, ON");
});

test("upsert replaces same name+coords, newest first, remove works", () => {
  const updated = { ...winchester, id: "b", radiusKm: 100 };
  const list = upsertSavedLocation([winchester], updated);
  assert.equal(list.length, 1);
  assert.equal(list[0].radiusKm, 100);
  assert.deepEqual(removeSavedLocation(list, "b"), []);
});

test("watchlist parse dedupes, toggle adds and removes", () => {
  const parsed = parseWatchlist(JSON.stringify([
    { label: "Wilson's Grain – Prescott, ON", commodity: "Corn" },
    { label: "Wilson's Grain – Prescott, ON", commodity: "corn" },
    { label: "", commodity: "Corn" },
  ]));
  assert.equal(parsed.length, 1);
  assert.ok(isWatched(parsed, "Wilson's Grain – Prescott, ON", "CORN"));
  const added = toggleWatchItem(parsed, "ADM – Windsor, ON", "Soybeans");
  assert.equal(added.length, 2);
  assert.equal(toggleWatchItem(added, "ADM – Windsor, ON", "Soybeans").length, 1);
  assert.deepEqual(parseWatchlist("{broken"), []);
});
