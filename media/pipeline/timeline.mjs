// Do roteiro, da voz e dos clipes sai uma linha do tempo por idioma. Nenhum idioma empresta o tempo de outro.
import { readFile } from "node:fs/promises";
import path from "node:path";

export const FPS = 30;
const BEFORE = 0.45;
const AFTER = 0.6;
const BETWEEN = 0.35;
const json = async (file) => JSON.parse(await readFile(file, "utf8"));
export const readStoryboard = (root, id) => json(path.join(root, "storyboards", `${id}.json`));
/** Um campo vale para todos os idiomas ou traz um valor para cada um. */
const inLocale = (value, locale) => (value && typeof value === "object" && !Array.isArray(value) && locale in value ? value[locale] : value);

export async function buildTimeline(root, id, locale) {
  const board = await readStoryboard(root, id);
  const voice = await json(path.join(root, "build", "voice", id, locale, "voice.json"));
  const scenes = [];
  const lines = [];
  let clock = 0;
  for (const scene of board.scenes) {
    const start = clock;
    const clip = scene.clip ? await json(path.join(root, "build", "clips", scene.clip, locale, "clip.json")) : null;
    const events = [];
    let now = start + (scene.before ?? BEFORE);
    let busy = now;
    if (clip) {
      const [first] = scene.lines.flatMap((line) => inLocale(line.beats, locale) ?? []).filter((beat) => beat.play);
      if (!clip.steps[first?.play]) throw new Error(`${scene.id}: o clipe não tem o passo ${first?.play}.`);
      events.push({ at: start, still: clip.steps[first.play].events[0].still, fade: 0 }, { at: start, cursor: clip.steps[first.play].from, duration: 0 });
    }
    for (const [index, line] of scene.lines.entries()) {
      const spoken = voice.lines[`${scene.id}.${index}`];
      if (spoken?.text !== line.say[locale]) throw new Error(`${scene.id}.${index} ${locale}: gere a voz de novo, o texto mudou.`);
      lines.push({ scene: scene.id, index, start: now, end: now + spoken.seconds, file: spoken.file, text: spoken.text, words: spoken.words.map((w) => ({ ...w, start: w.start + now, end: w.end + now })) });
      for (const beat of inLocale(line.beats, locale) ?? []) {
        // `at` é fração da fala; sem ele, a ação começa quando a anterior acaba.
        const at = Math.max(beat.at === undefined ? busy : now + beat.at * spoken.seconds, beat.play ? busy : 0);
        if (beat.play) {
          const step = clip.steps[beat.play];
          if (!step) throw new Error(`${scene.id}: o clipe não tem o passo ${beat.play}.`);
          const speed = (beat.speed ?? 1) * 1000;
          for (const event of step.events) events.push({ ...event, at: at + event.at / speed, ...(event.duration ? { duration: event.duration / speed } : {}), ...(event.fade ? { fade: Math.min(0.11, event.fade / 1000) } : {}) });
          busy = at + step.duration / speed;
        }
        // Itens numerados de um quadro ou de uma lista ao lado da tela: aparecem até o de número `show`.
        if ("show" in beat) events.push({ at, show: beat.show });
        for (const kind of ["zoom", "spotlight"]) if (kind in beat) {
          const region = beat[kind] === null ? null : clip.regions[beat[kind]];
          if (region === undefined) throw new Error(`${scene.id}: o clipe não tem a área ${beat[kind]}.`);
          events.push({ at, [kind]: region });
        }
      }
      now = Math.max(now + spoken.seconds, busy) + (line.after ?? BETWEEN);
      busy = Math.max(busy, now);
    }
    clock = Math.ceil((now - BETWEEN + (scene.after ?? AFTER)) * FPS) / FPS;
    scenes.push({ id: scene.id, card: scene.card, clip: scene.clip, viewport: clip?.viewport, folder: clip ? path.join(root, "build", "clips", scene.clip, locale) : null, chapter: inLocale(scene.chapter, locale), text: inLocale(scene.text, locale), start, end: clock, events: events.sort((a, b) => a.at - b.at) });
  }
  const posterLine = lines.find((line) => line.scene === board.poster.scene && line.index === board.poster.line);
  const poster = posterLine.start + board.poster.at * (posterLine.end - posterLine.start);
  return { id, locale, title: inLocale(board.title, locale), duration: clock, poster, scenes, lines, voice: voice.voice };
}
