import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript-legacy";
import * as jsx from "react/jsx-runtime";

function mount(responses) {
  const variables = [];
  let cursor = 0, dependencies, cleanup;
  const module = { exports: {} };
  const source = fs.readFileSync(new URL("../src/pages/admin/Users.tsx", import.meta.url), "utf8");
  const js = ts.transpileModule(source, { compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX,
  } }).outputText;
  const deps = {
    "react/jsx-runtime": jsx,
    react: {
      useState(initial) {
        const i = cursor++;
        if (!(i in variables)) variables[i] = initial;
        return [variables[i], (value) => { variables[i] = typeof value === "function" ? value(variables[i]) : value; }];
      },
      useEffect(effect, next) {
        if (!dependencies || next.some((value, i) => value !== dependencies[i])) {
          cleanup?.();
          dependencies = next;
          cleanup = effect();
        }
      },
    },
    "react-router-dom": { Link: "link" },
    "lucide-react": { ChevronRight: "icon" },
    "../../components/PlanBadge": "badge",
    "../../lib/admin": {
      fetchAdminOrgs: () => responses.shift()(),
      formatDate: () => "—",
      formatFileLimit: String,
    },
  };
  vm.runInNewContext(js, { exports: module.exports, module, require: (name) => deps[name], Error });
  return () => { cursor = 0; return module.exports.default(); };
}
function walk(tree, visit) {
  if (Array.isArray(tree)) return tree.forEach((node) => walk(node, visit));
  if (tree == null || typeof tree === "boolean") return;
  visit(tree);
  walk(tree.props?.children, visit);
}
function inspect(tree) {
  const text = [];
  let retry;
  walk(tree, (node) => {
    if (typeof node === "string") text.push(node);
    if (node.type === "button" && node.props.children === "Retry loading firms") retry = node.props.onClick;
  });
  return { text: text.join(" "), retry };
}
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("failed firm list shows retry, not an empty registry; retry can load a firm", async () => {
  const render = mount([
    () => Promise.reject(new Error("Temporary admin service error")),
    () => Promise.resolve([{ id: "firm-1", name: "Example Practice", files_used: 1, file_limit: 10 }]),
  ]);
  assert.match(inspect(render()).text, /Loading firms/);
  await settle();
  const failure = inspect(render());
  assert.match(failure.text, /Temporary admin service error/);
  assert.doesNotMatch(failure.text, /No firms registered yet/);
  assert.equal(typeof failure.retry, "function");
  failure.retry();
  assert.match(inspect(render()).text, /Loading firms/);
  await settle();
  const success = inspect(render());
  assert.match(success.text, /Example Practice/);
  assert.doesNotMatch(success.text, /Temporary admin service error|No firms registered yet/);
});

test("a successful empty response still shows the empty registry", async () => {
  const render = mount([() => Promise.resolve([])]);
  render();
  await settle();
  const empty = inspect(render());
  assert.match(empty.text, /No firms registered yet/);
  assert.equal(empty.retry, undefined);
});
