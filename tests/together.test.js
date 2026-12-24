"use strict";
// The page loads every script into one shared space, so a name may be used only once.
const test = require("node:test"), fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const web = path.join(__dirname, "../lapcompare/web");

test("the page's scripts can be loaded together", () => {
  const names = [...fs.readFileSync(path.join(web, "index.html"), "utf8").matchAll(/<script src="\/([^"]+)"/g)].map((m) => m[1]);
  new vm.Script(names.map((n) => fs.readFileSync(path.join(web, n), "utf8")).join("\n;\n"));
});
