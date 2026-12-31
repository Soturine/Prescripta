#!/usr/bin/env node
/**
 * Monta a demonstração estática em `_demo/`: a interface, o Python para navegador e a API do projeto.
 *
 * Cada arquivo de terceiros vem de `frontend/demo/runtime.lock.json` e é conferido por SHA-256.
 * A página não busca nada em outro servidor.
 */
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync, copyFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const cache = path.join(root, ".tmp", "demo-cache");
const output = path.join(root, "_demo");
const lock = JSON.parse(readFileSync(path.join(root, "frontend/demo/runtime.lock.json"), "utf8"));

async function fetchPinned({ url, sha256 }) {
  const file = path.join(cache, path.basename(new URL(url).pathname));
  const matches = (data) => createHash("sha256").update(data).digest("hex") === sha256;
  if (existsSync(file) && matches(readFileSync(file))) return file;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  const data = Buffer.from(await response.arrayBuffer());
  if (!matches(data)) throw new Error(`Hash diferente do registrado: ${url}`);
  writeFileSync(file, data);
  return file;
}

const bytes = (file) => new Uint8Array(readFileSync(file));

function copyTree(python, from, to) {
  python.FS.mkdirTree(to);
  for (const entry of readdirSync(from, { withFileTypes: true })) {
    if (entry.name === "__pycache__") continue;
    const source = path.join(from, entry.name);
    if (entry.isDirectory()) copyTree(python, source, `${to}/${entry.name}`);
    else python.FS.writeFile(`${to}/${entry.name}`, bytes(source));
  }
}

mkdirSync(cache, { recursive: true });
const [runtime, wheels] = await Promise.all([
  Promise.all(lock.runtime.map(fetchPinned)),
  Promise.all(lock.wheels.map(fetchPinned)),
]);

const vite = spawnSync(
  process.execPath,
  [path.join(root, "frontend/node_modules/vite/bin/vite.js"), "build", "--config", "vite.demo.config.ts"],
  { cwd: path.join(root, "frontend"), stdio: "inherit" },
);
if (vite.status !== 0) process.exit(vite.status ?? 1);

// Compila com o mesmo Python que vai rodar na página: só ele gera o formato que a página aceita.
const { loadPyodide } = await import(pathToFileURL(path.join(cache, "pyodide.mjs")).href);
const python = await loadPyodide({ indexURL: `${cache}${path.sep}` });
python.FS.mkdirTree("/srv/site");
for (const wheel of wheels) python.unpackArchive(bytes(wheel), "wheel", { extractDir: "/srv/site" });
copyTree(python, path.join(root, "backend/app"), "/srv/backend/app");
python.FS.writeFile("/srv/VERSION", bytes(path.join(root, "VERSION")));
await python.runPythonAsync(`
import compileall, pathlib, shutil
licenses = ["Componentes baixados pela demonstração do Prescripta.\\n"
    "A interface está em interface.md. O Python e o Pyodide vêm de https://github.com/pyodide/pyodide "
    "(MPL-2.0) e https://github.com/python/cpython (PSF-2.0).\\n"]
for info in sorted(pathlib.Path("/srv/site").glob("*.dist-info")):
    texts = [path for path in sorted(info.rglob("*"))
             if path.is_file() and path.name.upper().startswith(("LICEN", "COPYING", "NOTICE"))]
    assert texts, f"sem licença: {info.name}"
    licenses += [f"\\n{'=' * 80}\\n{info.name.removesuffix('.dist-info')}\\n"]
    licenses += [path.read_text("utf-8", errors="replace") for path in texts]
pathlib.Path("/tmp/demo.txt").write_text("\\n".join(licenses), "utf-8")
assert compileall.compile_dir("/srv", quiet=1, legacy=True)
for source in pathlib.Path("/srv").rglob("*.py"):
    source.unlink()
shutil.make_archive("/tmp/server", "zip", "/srv")
`);

mkdirSync(path.join(output, "runtime"), { recursive: true });
writeFileSync(path.join(output, "runtime/server.zip"), python.FS.readFile("/tmp/server.zip"));
for (const file of runtime) copyFileSync(file, path.join(output, "runtime", path.basename(file)));
mkdirSync(path.join(output, "licenses"), { recursive: true });
writeFileSync(path.join(output, "licenses/demo.txt"), python.FS.readFile("/tmp/demo.txt"));

// A página usa o tamanho no progresso e a versão para não misturar arquivos de duas publicações.
const measured = ["pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json", "server.zip"].map((name) => {
  const data = readFileSync(path.join(output, "runtime", name));
  return [name, { size: data.length, version: createHash("sha256").update(data).digest("hex").slice(0, 12) }];
});
writeFileSync(path.join(output, "runtime/files.json"), JSON.stringify(Object.fromEntries(measured)));

const total = readdirSync(output, { recursive: true })
  .map((name) => statSync(path.join(output, name)))
  .reduce((sum, item) => sum + (item.isFile() ? item.size : 0), 0);
console.log(`Demonstração em _demo/: ${(total / 1e6).toFixed(1)} MB`);
