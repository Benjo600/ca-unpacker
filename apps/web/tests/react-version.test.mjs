import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import react from "react";
import reactDOM from "react-dom";

test("React and React DOM resolve to the same exact version", () => {
  const read = (name) => JSON.parse(readFileSync(new URL(name, import.meta.url), "utf8"));
  const { dependencies } = read("../package.json");
  const { packages } = read("../package-lock.json");
  assert.equal(react.version, reactDOM.version);
  assert.equal(dependencies.react, react.version);
  assert.equal(dependencies["react-dom"], reactDOM.version);
  assert.equal(packages["node_modules/react"].version, react.version);
  assert.equal(packages["node_modules/react-dom"].version, reactDOM.version);
});
