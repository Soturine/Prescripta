// Prepara tudo dentro desta pasta: Python, navegador e modelos conferidos por sha256. Uso: node setup.mjs [--bench]
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { createReadStream, createWriteStream, existsSync } from "node:fs";
import { mkdir, readFile, rename } from "node:fs/promises";
import path from "node:path";
import { pipeline } from "node:stream/promises";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));
const windows = process.platform === "win32";
const run = (command, args, env = {}) => {
  const { status } = spawnSync(command, args, { cwd: root, stdio: "inherit", env: { ...process.env, ...env } });
  if (status !== 0) throw new Error(`${command} ${args.join(" ")} falhou.`);
};
const sha = async (file) => { const hash = createHash("sha256"); await pipeline(createReadStream(file), hash); return hash.digest("hex"); };

const python = path.join(root, ".venv", ...(windows ? ["Scripts", "python.exe"] : ["bin", "python"]));
if (!existsSync(python)) run(windows ? "py" : "python3.12", [...(windows ? ["-3.12"] : []), "-m", "venv", ".venv"]);
// --no-deps: a lista já é completa, e o misaki declara extras que esta pasta não usa.
run(python, ["-m", "pip", "install", "--disable-pip-version-check", "--no-deps", "--only-binary", ":all:", "-r", "requirements.lock"], { PIP_CACHE_DIR: path.join(root, ".cache", "pip") });
run(process.execPath, [path.join(root, "node_modules", "playwright", "cli.js"), "install", "chromium"], { PLAYWRIGHT_BROWSERS_PATH: path.join(root, ".browsers") });

for (const model of JSON.parse(await readFile(path.join(root, "pipeline", "models.json"), "utf8"))) {
  if (model.bench && !process.argv.includes("--bench")) continue;
  const file = path.join(root, "models", model.file);
  if (!existsSync(file)) {
    console.log(`Baixando ${model.file}`);
    await mkdir(path.dirname(file), { recursive: true });
    const response = await fetch(model.url);
    if (!response.ok) throw new Error(`${model.url}: ${response.status}`);
    await pipeline(response.body, createWriteStream(`${file}.part`));
    await rename(`${file}.part`, file);
  }
  if ((await sha(file)) !== model.sha256) throw new Error(`${model.file} não confere com o sha256 registrado.`);
}
console.log("Pronto.");
