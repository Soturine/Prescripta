// Confere o arquivo pronto: formato, som, silêncios, legendas, fala e uma folha de quadros para olhar.
import { existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";

import { buildCues } from "./captions.mjs";
import { buildTimeline } from "./timeline.mjs";
import { ffmpeg, measure, probe, run } from "./tools.mjs";

const SHEET = 40;

export async function validate({ root, python, id, locale }) {
  const timeline = await buildTimeline(root, id, locale);
  const cues = buildCues(timeline);
  const base = path.join(root, "out", id, `prescripta-${id}.${locale}`);
  const problems = [], report = {};
  const check = (ok, text) => { if (!ok) problems.push(text); };

  for (const file of [`${base}.mp4`, `${base}.captioned.mp4`].filter((f) => existsSync(f))) {
    const name = path.basename(file), info = probe(file);
    const video = info.streams.find((s) => s.codec_type === "video"), audio = info.streams.find((s) => s.codec_type === "audio");
    check(video.codec_name === "h264" && video.profile === "High" && video.pix_fmt === "yuv420p", `${name}: vídeo ${video.codec_name} ${video.profile} ${video.pix_fmt}`);
    check(video.width === 1920 && video.height === 1080 && video.r_frame_rate === "30/1", `${name}: ${video.width}x${video.height} a ${video.r_frame_rate}`);
    check(audio?.codec_name === "aac" && audio.sample_rate === "48000", `${name}: áudio ${audio?.codec_name} ${audio?.sample_rate}`);
    check(Math.abs(Number(info.format.duration) - timeline.duration) < 0.15, `${name}: dura ${info.format.duration}, o roteiro pede ${timeline.duration}`);
    check(Math.abs(Number(video.duration) - Number(audio.duration)) < 0.15, `${name}: som e imagem com durações diferentes`);
    check(info.chapters.length === timeline.scenes.length, `${name}: ${info.chapters.length} capítulos`);
    const head = await readFile(file).then((b) => b.subarray(0, 64 * 1024).toString("latin1"));
    check(head.includes("moov"), `${name}: sem faststart`);
    const level = measure(file);
    report[name] = { lufs: Number(level.input_i), truePeak: Number(level.input_tp), megabytes: +(info.format.size / 1e6).toFixed(1) };
    check(Math.abs(report[name].lufs + 16) <= 1, `${name}: ${level.input_i} LUFS`);
    check(report[name].truePeak <= -1, `${name}: pico real ${level.input_tp} dBTP`);
  }

  for (const [i, cue] of cues.entries()) {
    const text = cue.lines.join(" "), length = cue.end - cue.start;
    check(cue.lines.length <= 2 && cue.lines.every((l) => l.length <= 42), `legenda larga: ${text}`);
    check(text.length / length <= 21, `legenda rápida (${(text.length / length).toFixed(0)} letras/s): ${text}`);
    check(length >= 0.9 && length <= 7.5, `legenda de ${length.toFixed(1)} s: ${text}`);
    check(!cues[i + 1] || cue.end <= cues[i + 1].start, `legendas sobrepostas: ${text}`);
  }
  const words = timeline.lines.flatMap((l) => l.words);
  const covered = words.filter((w) => cues.some((c) => c.start <= w.start + 0.05 && w.start < c.end)).length;
  check(covered === words.length, `${words.length - covered} palavras sem legenda no tempo da fala`);
  check(cues.map((c) => c.lines.join(" ")).join(" ") === timeline.lines.map((l) => l.text).join(" "), "a legenda não repete o texto do roteiro");

  const heard = JSON.parse(run(python, [path.join(root, "pipeline", "py", "validate.py"), `${base}.mp4`, path.join(root, "build", "render", id, locale, "timeline.json")], { env: { ...process.env, PYTHONUTF8: "1" } }).stdout);
  check(heard.wer <= 0.15, `WER ${heard.wer}: ${heard.heard}`);
  check(heard.clipped === 0, `${heard.clipped} amostras estouradas`);
  const long = heard.silences.filter(([a, b]) => b - a > 3);
  check(!long.length, `silêncios longos: ${JSON.stringify(long)}`);

  const shown = existsSync(`${base}.captioned.mp4`) ? `${base}.captioned.mp4` : `${base}.mp4`;
  const rate = SHEET / timeline.duration;
  ffmpeg(["-i", shown, "-vf", `fps=${rate}:start_time=0:round=near,scale=640:-1:flags=lanczos,tile=5x8:padding=8:color=0x465063`, "-frames:v", "1", "-update", "1", `${base}.contact.png`]);
  const result = { locale, ok: problems.length === 0, problems, files: report, wer: heard.wer, heard: heard.heard, silences: heard.silences, cues: cues.length };
  await writeFile(`${base}.validation.json`, `${JSON.stringify(result, null, 2)}\n`);
  console.log(`${locale}: ${result.ok ? "ok" : "REVER"} | WER ${heard.wer} | ${Object.values(report).map((r) => `${r.lufs} LUFS, ${r.truePeak} dBTP, ${r.megabytes} MB`).join(" | ")}${problems.map((p) => `\n  - ${p}`).join("")}`);
  return result.ok;
}
