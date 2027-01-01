// Legendas a partir do texto escrito, com o tempo real de cada palavra falada.
import { writeFile } from "node:fs/promises";

const WIDTH = 42;
const MAX_CPS = 20;
const SHORTEST = 1;
const GAP = 2 / 30;
const LEAD = 0.4;

/** Quebra em até duas linhas de 42, com a divisão mais equilibrada e de preferência depois de pontuação. */
function wrap(words) {
  const text = words.join(" ");
  if (text.length <= WIDTH) return [text];
  let best = null;
  for (let i = 1; i < words.length; i += 1) {
    const top = words.slice(0, i).join(" "), bottom = words.slice(i).join(" ");
    if (top.length > WIDTH || bottom.length > WIDTH) continue;
    const score = Math.abs(top.length - bottom.length) - (/[,.:;]$/.test(top) ? 12 : 0) + (words[i - 1].length <= 4 && !/[,.:;]$/.test(top) ? 14 : 0);
    if (!best || score < best.score) best = { score, lines: [top, bottom] };
  }
  return best?.lines ?? null;
}

/** Uma legenda por frase; frase longa demais é dividida, de preferência na vírgula. */
function chunks(words) {
  if (wrap(words.map((w) => w.word))) return [words];
  const size = (list) => list.map((w) => w.word).join(" ").length;
  let cut = 1, bestScore = Infinity;
  for (let i = 1; i < words.length; i += 1) {
    const score = Math.abs(size(words.slice(0, i)) - size(words.slice(i))) - (/[,:;]$/.test(words[i - 1].word) ? 30 : 0) + (words[i - 1].word.length <= 4 ? 20 : 0);
    if (score < bestScore) [bestScore, cut] = [score, i];
  }
  return [...chunks(words.slice(0, cut)), ...chunks(words.slice(cut))];
}

export function buildCues(timeline) {
  const cues = [];
  for (const line of timeline.lines) {
    const sentences = [[]];
    for (const word of line.words) {
      sentences.at(-1).push(word);
      if (/[.!?]$/.test(word.word)) sentences.push([]);
    }
    for (const part of sentences.filter((s) => s.length).flatMap(chunks)) cues.push({ start: part[0].start, end: part.at(-1).end, lines: wrap(part.map((w) => w.word)) });
  }
  for (const [i, cue] of cues.entries()) {
    const room = (cues[i + 1]?.start ?? timeline.duration) - GAP;
    const needed = Math.max(SHORTEST, cue.lines.join(" ").length / MAX_CPS);
    cue.end = Math.min(room, Math.max(cue.end + 0.25, cue.start + needed));
  }
  // Sem espaço depois, a legenda curta começa um pouco antes da fala, com a folga que a anterior tiver.
  for (const [i, cue] of cues.entries()) {
    const before = cues[i - 1];
    const missing = cue.lines.join(" ").length / MAX_CPS - (cue.end - cue.start);
    if (!before || missing <= 0) continue;
    const spare = before.end - before.start - Math.max(SHORTEST, before.lines.join(" ").length / MAX_CPS);
    const early = Math.min(missing, LEAD, Math.max(0, cue.start - GAP - before.end + Math.max(0, spare)));
    cue.start -= early;
    before.end = Math.min(before.end, cue.start - GAP);
  }
  return cues;
}

const clock = (seconds, mark = ".") => {
  const ms = Math.round(seconds * 1000);
  const two = (v) => String(Math.floor(v)).padStart(2, "0");
  return `${two(ms / 3.6e6)}:${two((ms / 6e4) % 60)}:${two((ms / 1000) % 60)}${mark}${String(ms % 1000).padStart(3, "0")}`;
};

/** Tudo o que aparece escrito fora da aplicação, na ordem em que aparece. */
const onScreen = ({ rows = [], points = [], chips = [], commands = [], ...rest }) => [
  ...Object.values(rest), ...(chips.length ? [chips.join(", ")] : []), ...points, ...commands.map((c) => `\`${c}\``),
  ...rows.flatMap((row) => [...(row.label ? [row.label] : []), ...row.items.map(([name, detail]) => `${name}: ${detail}`)]),
];

export async function writeTexts(timeline, cues, base) {
  const { locale, scenes, lines, title } = timeline;
  await writeFile(`${base}.vtt`, `WEBVTT\nLanguage: ${locale}\n\n${cues.map((c) => `${clock(c.start)} --> ${clock(c.end)}\n${c.lines.join("\n")}`).join("\n\n")}\n`);
  await writeFile(`${base}.srt`, `${cues.map((c, i) => `${i + 1}\n${clock(c.start, ",")} --> ${clock(c.end, ",")}\n${c.lines.join("\n")}`).join("\n\n")}\n`);
  await writeFile(`${base}.chapters.vtt`, `WEBVTT\n\n${scenes.map((s) => `${clock(s.start)} --> ${clock(s.end)}\n${s.chapter}`).join("\n\n")}\n`);
  const at = (s) => clock(s).slice(3, 8);
  const body = scenes.map((s) => `## ${at(s.start)} ${s.chapter}\n\n${lines.filter((l) => l.scene === s.id).map((l) => l.text).join("\n\n")}${s.text ? `\n\n> ${onScreen(s.text).join("  \n> ")}` : ""}`);
  await writeFile(`${base}.transcript.md`, `# ${title}\n\n${body.join("\n\n")}\n`);
}
