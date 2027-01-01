// Copia para docs/assets o que o site e os READMEs usam. Os MP4 ficam em `out/`, para anexar à release.
import { spawnSync } from "node:child_process";
import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

import { chromium } from "playwright";

import { ffmpeg } from "./tools.mjs";

const RELEASE = "media-2.1.0";
const json = async (file) => JSON.parse(await readFile(file, "utf8"));

/** O pôster com o sinal de tocar: no README, a imagem só parece um vídeo se o triângulo estiver nela. */
async function thumbnail(browser, poster, file) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(poster).href);
  await page.evaluate((source) => {
    document.body.innerHTML = `<style>body{margin:0}img{width:1280px;height:720px;display:block}
      b{position:absolute;left:88%;top:74%;width:150px;height:150px;margin:-75px;border-radius:50%;background:#143d8d;box-shadow:0 0 0 8px #fff}
      b::after{content:"";position:absolute;left:56px;top:42px;border:33px solid transparent;border-left:54px solid #fff;border-right:0}</style><img src="${source}"><b></b>`;
  }, pathToFileURL(poster).href);
  await page.locator("img").evaluate((image) => image.decode());
  const shot = file.replace(/webp$/, "png");
  await page.screenshot({ path: shot });
  ffmpeg(["-i", shot, "-c:v", "libwebp", "-quality", "85", file]);
  await rm(shot);
  await page.close();
}

export async function publish({ root, id, locales }) {
  if (id !== "tour") throw new Error("Só o `tour` vai para o site; a animação do README sai do `story` junto com ele.");
  const repository = path.join(root, ".."), assets = path.join(repository, "docs", "assets");
  const origin = spawnSync("git", ["rev-parse", "HEAD"], { cwd: repository, encoding: "utf8" }).stdout.trim();
  const browser = await chromium.launch({ args: ["--allow-file-access-from-files"] });
  const videos = {};
  for (const locale of locales) {
    const base = path.join(root, "out", id, `prescripta-${id}.${locale}`);
    const folder = path.join(assets, "video", locale), readme = path.join(assets, "readme", locale);
    await mkdir(folder, { recursive: true });
    await cp(`${base}.poster.jpg`, path.join(folder, "poster.jpg"));
    await cp(`${base}.vtt`, path.join(folder, "captions.vtt"));
    await cp(`${base}.transcript.md`, path.join(folder, "transcript.md"));
    await thumbnail(browser, `${base}.poster.jpg`, path.join(readme, "video.webp"));
    await cp(path.join(root, "out", "story", `prescripta-story.${locale}.gif`), path.join(readme, "demo.gif"));
    const made = await json(`${base}.manifest.json`), checked = await json(`${base}.validation.json`);
    if (!checked.ok) throw new Error(`${locale}: o vídeo não passou na validação.`);
    videos[locale] = {
      file: made.file, seconds: made.duration, bytes: made.bytes, sha256: made.sha256, video: made.video, audio: made.audio,
      loudness: checked.files[made.file], captions: "captions.vtt", transcript: "transcript.md", poster: "poster.jpg", voice: made.voice,
    };
  }
  await browser.close();
  const first = await json(path.join(root, "out", id, `prescripta-${id}.${locales[0]}.manifest.json`));
  await writeFile(path.join(assets, "video", "manifest.json"), `${JSON.stringify({
    source: `https://github.com/Soturine/Prescripta/releases/download/${RELEASE}`, appVersion: first.appVersion, origin,
    capture: "Demonstração do navegador, com relógio fixo e só dados fictícios", generator: "media/", licenses: first.licenses, videos,
  }, null, 2)}\n`);
}
