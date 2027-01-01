// Uso: node media.mjs <app|voice|capture|render|captions|validate|gif|publish|all> <roteiro> [--locale pt-BR] [--captioned]
import { spawnSync } from "node:child_process";
import { cp, mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));
process.env.PLAYWRIGHT_BROWSERS_PATH ??= path.join(root, ".browsers");
const python = path.join(root, ".venv", ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]));

// `app` vale para qualquer roteiro.
const [command, id = command === "app" ? "tour" : undefined, ...flags] = process.argv.slice(2);
const { buildTimeline, readStoryboard } = await import("./pipeline/timeline.mjs");
if (!id) throw new Error("Uso: node media.mjs <app|voice|capture|render|captions|validate|gif|publish|all> <roteiro> [--locale pt-BR] [--captioned]");
const board = await readStoryboard(root, id);
const chosen = flags.includes("--locale") ? [flags[flags.indexOf("--locale") + 1]] : board.locales;

const steps = {
  /** Traz a demonstração montada no repositório (`node scripts/build_demo.mjs`), os catálogos e a versão. */
  async app() {
    const repository = path.join(root, "..");
    await rm(path.join(root, "app"), { recursive: true, force: true });
    await cp(path.join(repository, "_demo"), path.join(root, "app", "demo"), { recursive: true });
    await cp(path.join(repository, "frontend", "src", "i18n", "locales"), path.join(root, "app", "locales"), { recursive: true });
    await cp(path.join(repository, "VERSION"), path.join(root, "app", "VERSION"));
  },
  async voice() {
    const { status } = spawnSync(python, [path.join(root, "pipeline", "py", "voice.py"), id, ...chosen], { stdio: "inherit", env: { ...process.env, PYTHONUTF8: "1", PYTHONWARNINGS: "ignore" } });
    if (status !== 0) throw new Error("A voz falhou.");
  },
  async capture() {
    const { captureClip } = await import("./pipeline/capture.mjs");
    const clips = [...new Set(board.scenes.map((scene) => scene.clip).filter(Boolean))];
    const only = flags.includes("--clip") ? [flags[flags.indexOf("--clip") + 1]] : clips;
    const jobs = only.flatMap((clip) => chosen.map((locale) => ({ root, clip, locale })));
    // Três navegadores por vez: cada um carrega o sistema inteiro.
    await Promise.all(Array.from({ length: 3 }, async () => { for (let job = jobs.shift(); job; job = jobs.shift()) await captureClip(job); }));
  },
  async render() {
    const { render } = await import("./pipeline/render.mjs");
    for (const locale of chosen) await render({ root, id, locale, burned: flags.includes("--captioned") });
  },
  async captions() {
    const { buildCues, writeTexts } = await import("./pipeline/captions.mjs");
    await mkdir(path.join(root, "out", id), { recursive: true });
    for (const locale of chosen) {
      const timeline = await buildTimeline(root, id, locale);
      await writeTexts(timeline, buildCues(timeline), path.join(root, "out", id, `prescripta-${id}.${locale}`));
    }
  },
  async validate() {
    const { validate } = await import("./pipeline/validate.mjs");
    let ok = true;
    for (const locale of chosen) ok = (await validate({ root, python, id, locale })) && ok;
    if (!ok) process.exitCode = 1;
  },
  /** GIF com a legenda na imagem, a partir do vídeo `--captioned`. */
  async gif() {
    const { ffmpeg } = await import("./pipeline/tools.mjs");
    for (const locale of chosen) {
      const base = path.join(root, "out", id, `prescripta-${id}.${locale}`);
      ffmpeg(["-i", `${base}.captioned.mp4`, "-vf", "fps=10,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", `${base}.gif`]);
    }
  },
  /** Leva ao repositório o que é leve: pôster, legendas, transcrição, miniatura, animação e a ficha. O MP4 vai para a release. */
  async publish() {
    const { publish } = await import("./pipeline/publish.mjs");
    await publish({ root, id, locales: chosen });
  },
  async all() { for (const step of ["voice", "capture", "render", "validate"]) await steps[step](); },
};
if (!steps[command]) throw new Error(`Comando desconhecido: ${command}`);
await steps[command]();
