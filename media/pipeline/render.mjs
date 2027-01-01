// Desenha cada quadro na página de composição e monta o arquivo final com o som normalizado.
import { createHash } from "node:crypto";
import { once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

import { chromium } from "playwright";

import { buildCues, writeTexts } from "./captions.mjs";
import { buildTimeline, FPS } from "./timeline.mjs";
import { ffmpeg, measure, pipeTo, probe, THREADS } from "./tools.mjs";

const PAGES = Number(process.env.MEDIA_PAGES ?? 2);

async function openStage(browser, root, timeline, cues) {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  await page.goto(pathToFileURL(path.join(root, "pipeline", "compose", "index.html")).href);
  const scenes = timeline.scenes.map((scene) => ({ ...scene, url: scene.folder && pathToFileURL(scene.folder).href }));
  await page.evaluate(([data, list]) => window.load(data, list), [{ ...timeline, scenes }, cues]);
  const session = await page.context().newCDPSession(page);
  return {
    at: (t, paint = true) => page.evaluate(([time, draw]) => window.at(time, draw), [t, paint]),
    shoot: async () => Buffer.from((await session.send("Page.captureScreenshot", { format: "png", optimizeForSpeed: true })).data, "base64"),
  };
}

/** Quadro igual ao anterior não é desenhado de novo; só os diferentes são repartidos entre as páginas. */
async function drawFrames(stages, total, write) {
  const plan = [];
  let signature = null;
  for (let frame = 0; frame < total; frame += 1) {
    const now = await stages[0].at(frame / FPS, false);
    if (now === signature) plan.at(-1).repeat += 1;
    else plan.push({ frame, repeat: 1 });
    signature = now;
  }
  const ready = new Map();
  let written = 0, wake = () => {};
  // Divisão fixa: cada página desenha sempre os mesmos quadros, na mesma ordem.
  const workers = stages.map(async (stage, first) => {
    for (let turn = first; turn < plan.length; turn += stages.length) {
      while (turn - written > 24) await new Promise((resolve) => setTimeout(resolve, 15));
      await stage.at(plan[turn].frame / FPS);
      ready.set(turn, await stage.shoot());
      wake();
    }
  });
  const writer = (async () => {
    for (; written < plan.length; written += 1) {
      while (!ready.has(written)) await new Promise((resolve) => { wake = resolve; setTimeout(resolve, 100); });
      for (let i = 0; i < plan[written].repeat; i += 1) await write(ready.get(written));
      ready.delete(written);
    }
  })();
  await Promise.all([...workers, writer]);
  return plan.length;
}

function mixVoice(timeline, folder) {
  const raw = path.join(folder, "voice.wav"), final = path.join(folder, "voice-16lufs.wav");
  const inputs = timeline.lines.flatMap((line) => ["-i", line.file]);
  const delays = timeline.lines.map((line, i) => `[${i}:a]aresample=48000:resampler=soxr,aformat=sample_fmts=fltp:channel_layouts=mono,adelay=${Math.round(line.start * 48000)}S[a${i}]`);
  const mix = `${timeline.lines.map((_, i) => `[a${i}]`).join("")}amix=inputs=${timeline.lines.length}:normalize=0:duration=longest,apad=whole_dur=${timeline.duration},pan=stereo|c0=c0|c1=c0[out]`;
  ffmpeg([...inputs, "-filter_complex", [...delays, mix].join(";"), "-map", "[out]", "-c:a", "pcm_f32le", raw]);
  // Limitador leve antes da norma: sem ele, um pico isolado obriga o loudnorm a comprimir em vez de só dar ganho.
  const level = measure(raw);
  const gain = -16 - Number(level.input_i);
  const tamed = path.join(folder, "voice-tamed.wav");
  ffmpeg(["-i", raw, "-af", `volume=${gain}dB,alimiter=limit=0.75:attack=2:release=60:level=false`, "-c:a", "pcm_f32le", tamed]);
  const m = measure(tamed);
  ffmpeg(["-i", tamed, "-af", `loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true,aresample=48000`, "-c:a", "pcm_s24le", final]);
  return final;
}

export async function render({ root, id, locale, burned = false }) {
  const began = Date.now();
  const timeline = await buildTimeline(root, id, locale);
  const cues = buildCues(timeline);
  const work = path.join(root, "build", "render", id, locale);
  const out = path.join(root, "out", id);
  await mkdir(work, { recursive: true });
  await mkdir(out, { recursive: true });
  const base = path.join(out, `prescripta-${id}.${locale}`);
  const file = `${base}${burned ? ".captioned" : ""}.mp4`;
  await writeTexts(timeline, cues, base);
  await writeFile(path.join(work, "timeline.json"), JSON.stringify(timeline, null, 1));

  const sound = mixVoice(timeline, work);
  const chapters = timeline.scenes.map((s) => `[CHAPTER]\nTIMEBASE=1/1000\nSTART=${Math.round(s.start * 1000)}\nEND=${Math.round(s.end * 1000)}\ntitle=${s.chapter}`).join("\n");
  await writeFile(path.join(work, "meta.txt"), `;FFMETADATA1\ntitle=${timeline.title}\nlanguage=${locale}\n${chapters}\n`);

  const browser = await chromium.launch();
  const total = Math.round(timeline.duration * FPS);
  let unique;
  try {
    const stages = await Promise.all(Array.from({ length: PAGES }, () => openStage(browser, root, timeline, burned ? cues : [])));
    const encoder = pipeTo([
      "-f", "image2pipe", "-c:v", "png", "-framerate", String(FPS), "-i", "pipe:0", "-i", sound, "-i", path.join(work, "meta.txt"),
      "-map", "0:v", "-map", "1:a", "-map_metadata", "2", "-map_chapters", "2",
      "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
      "-c:v", "libx264", "-profile:v", "high", "-level", "4.1", "-preset", "slow", "-crf", "17", "-g", String(FPS * 4), "-threads", THREADS,
      "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
      "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-metadata:s:a:0", `language=${{ pt: "por", en: "eng", es: "spa" }[locale.slice(0, 2)]}`,
      "-movflags", "+faststart", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact", "-t", String(total / FPS), file,
    ]);
    const done = once(encoder, "close");
    unique = await drawFrames(stages, total, async (png) => { if (!encoder.stdin.write(png)) await once(encoder.stdin, "drain"); });
    encoder.stdin.end();
    const [code] = await done;
    if (code !== 0) throw new Error("O ffmpeg não fechou o vídeo.");
    if (!burned) {
      await stages[0].at(Math.round(timeline.poster * FPS) / FPS);
      await writeFile(`${base}.poster.png`, await stages[0].shoot());
      ffmpeg(["-i", `${base}.poster.png`, "-q:v", "3", `${base}.poster.jpg`]);
    }
  } finally { await browser.close(); }

  const seconds = (Date.now() - began) / 1000;
  const info = probe(file), video = info.streams.find((s) => s.codec_type === "video"), audio = info.streams.find((s) => s.codec_type === "audio");
  const clips = timeline.scenes.filter((s) => s.folder);
  const appVersion = clips.length ? JSON.parse(await readFile(path.join(clips[0].folder, "clip.json"), "utf8")).appVersion : null;
  const hash = createHash("sha256").update(await readFile(file)).digest("hex");
  await writeFile(file.replace(/mp4$/, "manifest.json"), `${JSON.stringify({
    file: path.basename(file), title: timeline.title, locale, appVersion, duration: Number(info.format.duration), bytes: Number(info.format.size), sha256: hash,
    video: { codec: video.codec_name, profile: video.profile, width: video.width, height: video.height, fps: FPS, pixelFormat: video.pix_fmt },
    audio: { codec: audio.codec_name, sampleRate: Number(audio.sample_rate), channels: audio.channels },
    captions: burned ? "open" : "sidecar", voice: timeline.voice,
    licenses: { app: "Apache-2.0", font: "Atkinson Hyperlegible Next, SIL OFL 1.1", logoIcon: "Lucide heart-pulse, ISC", voiceModel: timeline.voice.license },
    render: { seconds: Math.round(seconds), frames: total, drawn: unique },
  }, null, 2)}\n`);
  console.log(`${path.basename(file)}: ${timeline.duration.toFixed(1)} s de vídeo em ${seconds.toFixed(0)} s, ${unique} de ${total} quadros desenhados`);
}
