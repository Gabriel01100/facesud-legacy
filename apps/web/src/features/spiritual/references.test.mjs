import test from "node:test";
import assert from "node:assert/strict";
import { filterScriptures, passageLabel } from "./references.ts";

const scriptures = [
  { work: "old_testament", book: "Isaías", chapter: 40, verse_start: 28, verse_end: 31 },
  { work: "book_of_mormon", book: "1 Nefi", chapter: 3, verse_start: 7, verse_end: null },
];

test("formats verse ranges and individual verses", () => {
  assert.equal(passageLabel(scriptures[0]), "Isaías 40:28–31");
  assert.equal(passageLabel(scriptures[1]), "1 Nefi 3:7");
});

test("filters references by work and ignores accents and case", () => {
  assert.deepEqual(filterScriptures(scriptures, "", "  ISAIAS 40 "), [scriptures[0]]);
  assert.deepEqual(filterScriptures(scriptures, "book_of_mormon", ""), [scriptures[1]]);
  assert.deepEqual(filterScriptures(scriptures, "new_testament", "Isaías"), []);
});
