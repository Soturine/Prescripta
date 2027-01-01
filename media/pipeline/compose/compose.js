// `at(t)` desenha o instante t e devolve uma assinatura: quadros com a mesma assinatura são o mesmo quadro.
const STAGE = { width: 1760, height: 880 };
const MAX_ZOOM = 2.1;
const CAMERA_TIME = 0.9;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
const out = (t) => 1 - (1 - t) ** 3;
const round = (v, n = 3) => Number(v.toFixed(n));
const element = (tag, className, parent, text) => { const e = document.createElement(tag); if (className) e.className = className; if (text) e.textContent = text; parent?.append(e); return e; };
const before = (events, kind, t) => events.filter((e) => kind in e && e.at <= t);

let scenes, captions;

window.load = (timeline, cues) => {
  captions = cues;
  scenes = timeline.scenes.map((scene) => {
    const root = element("section", `scene ${scene.card ? "card" : "app"}`, document.getElementById("scenes"));
    if (scene.card) {
      if (scene.card === "flow" || scene.card === "facts") return { ...scene, root, items: diagram(scene, root) };
      element("img", "", root).src = "../../assets/logo-light.png";
      element("h1", "", root, scene.text.headline);
      if (scene.text.url) element("p", "url", root, scene.text.url);
      for (const command of scene.text.commands ?? []) element("code", "", root, command);
      const chips = scene.text.chips ? element("ul", "chips", root) : null;
      const items = (scene.text.chips ?? []).map((text) => element("li", "", chips, text));
      element("p", "note", root, scene.text.note);
      return { ...scene, root, items };
    }
    const fit = Math.min(STAGE.width / scene.viewport.width, STAGE.height / scene.viewport.height);
    const size = { width: Math.round(scene.viewport.width * fit), height: Math.round(scene.viewport.height * fit) };
    const header = element("header", "", root);
    element("h2", "", header, scene.chapter);
    element("img", "", header).src = "../../assets/logo-light.png";
    const frame = element("div", "window", root);
    const canvas = element("canvas", "", frame);
    Object.assign(canvas, size);
    // Tela de telefone: vai para a direita e deixa a esquerda para as palavras-chave.
    Object.assign(frame.style, { width: `${size.width}px`, height: `${size.height}px`, left: `${80 + (STAGE.width - size.width) * (size.width < STAGE.width ? 0.86 : 0)}px` });
    const list = scene.text?.points ? element("ul", "points", root) : null;
    const items = (scene.text?.points ?? []).map((text) => element("li", "", list, text));
    // Desenho na CPU: com <img>, o navegador escolhe o filtro de redução conforme a pressa e o quadro varia entre execuções.
    const paint = canvas.getContext("2d", { alpha: false, willReadFrequently: true });
    const spot = element("div", "spot", frame), ring = element("div", "ring", frame);
    const cursor = element("div", "cursor", frame);
    cursor.innerHTML = '<svg width="44" height="44" viewBox="0 0 24 24"><path d="M1 1l15 11-6.6 1.1L6 19z" fill="#111827" stroke="#fff" stroke-width="1.5"/></svg>';
    return { ...scene, root, size, items, paint, bitmaps: new Map(), spot, ring, cursor };
  });
  return document.fonts.load('700 40px "Atkinson Hyperlegible Next"').then(() => undefined);
};

/** Quadro em partes: caminho de um pedido (flow) ou números medidos (facts). As partes acendem na ordem da fala. */
function diagram(scene, root) {
  const header = element("header", "", root);
  element("h2", "", header, scene.chapter);
  element("img", "", header).src = "../../assets/logo-light.png";
  const board = element("div", "board", root);
  return scene.text.rows.flatMap((row) => {
    const lane = element("div", `lane ${row.kind ?? ""}`, board);
    if (row.label) element("p", "label", lane, row.label);
    return row.items.map(([name, detail]) => {
      const part = element("div", "part", lane);
      element("strong", "", part, name);
      element("span", "", part, detail);
      return part;
    });
  });
}

/** Mostra as partes até o número pedido pela fala. */
function reveal(scene, t) {
  const shows = before(scene.events, "show", t);
  return scene.items.map((item, i) => {
    const since = shows.find((e) => e.show > i)?.at;
    const p = since === undefined ? 0 : round(out(clamp((t - since - (i - (shows.filter((e) => e.at < since).at(-1)?.show ?? 0)) * 0.12) / 0.5)));
    item.style.cssText = `opacity:${p};transform:translateY(${round((1 - p) * 16, 2)}px)`;
    return p;
  }).join(",");
}

/** Enquadra a área com folga, sem passar da borda da tela capturada nem do limite de nitidez. */
function view(region, unit, size) {
  if (!region) return { scale: 1, x: 0, y: 0 };
  const scale = clamp(Math.min((size.width * 0.78) / (region.width * unit), (size.height * 0.6) / (region.height * unit)), 1, MAX_ZOOM);
  const place = (center, room) => clamp(room / 2 - center * unit * scale, room - room * scale, 0);
  return { scale, x: place(region.x + region.width / 2, size.width), y: place(region.y + region.height / 2, size.height) };
}

function cameraAt(events, t, unit, size) {
  let current = view(null, unit, size);
  for (const [i, move] of before(events, "zoom", t).entries()) {
    const list = events.filter((e) => "zoom" in e);
    const until = Math.min(t, list[i + 1]?.at ?? Infinity);
    const p = ease(clamp((until - move.at) / CAMERA_TIME)), to = view(move.zoom, unit, size);
    current = { scale: current.scale + (to.scale - current.scale) * p, x: current.x + (to.x - current.x) * p, y: current.y + (to.y - current.y) * p };
  }
  return current;
}

async function bitmap(scene, file) {
  const { bitmaps } = scene;
  if (!bitmaps.has(file)) {
    const image = new Image();
    image.src = `${scene.url}/${file}`;
    await image.decode();
    bitmaps.set(file, await createImageBitmap(image));
    if (bitmaps.size > 3) { const [oldest, old] = bitmaps.entries().next().value; old.close(); bitmaps.delete(oldest); }
  }
  return bitmaps.get(file);
}

function drawApp(scene, t) {
  const { events, size } = scene, unit = size.width / scene.viewport.width;
  const stills = before(events, "still", t), still = stills.at(-1), previous = stills.at(-2);
  const fade = still.fade ? clamp((t - still.at) / still.fade) : 1;
  const layers = fade < 1 && previous ? [[previous.still, 1], [still.still, round(fade)]] : [[still.still, 1]];

  const camera = cameraAt(events, t, unit, size);
  const place = [round(camera.x, 2), round(camera.y, 2), round(camera.scale, 4)];
  const onScreen = ([x, y]) => [round(x * unit * camera.scale + camera.x, 2), round(y * unit * camera.scale + camera.y, 2)];

  const moves = before(events, "cursor", t), move = moves.at(-1), from = moves.at(-2)?.cursor ?? move.cursor;
  const p = move.duration ? ease(clamp((t - move.at) / move.duration)) : 1;
  const [cx, cy] = onScreen([from[0] + (move.cursor[0] - from[0]) * p, from[1] + (move.cursor[1] - from[1]) * p]);
  scene.cursor.style.transform = `translate(${cx}px,${cy}px)`;

  const click = before(events, "click", t).at(-1), wave = click ? clamp((t - click.at) / 0.45) : 1;
  const [rx, ry] = onScreen(click?.click ?? [0, 0]);
  scene.ring.style.cssText = `transform:translate(${rx}px,${ry}px) scale(${round(0.35 + 0.65 * out(wave))});opacity:${round(wave < 1 ? 1 - wave : 0)}`;

  // O contorno espera a câmera chegar antes de aparecer.
  const spots = before(events, "spotlight", t), spot = spots.at(-1);
  const glow = spot?.spotlight ? clamp((t - spot.at - CAMERA_TIME * 0.7) / 0.35) : 0;
  let box = "";
  if (glow) {
    const pad = 12 / camera.scale, r = spot.spotlight;
    const [x, y] = onScreen([r.x - pad, r.y - pad]), [right, bottom] = onScreen([r.x + r.width + pad, r.y + r.height + pad]);
    box = `left:${x}px;top:${y}px;width:${round(right - x, 2)}px;height:${round(bottom - y, 2)}px;`;
  }
  scene.spot.style.cssText = `${box}opacity:${round(glow)}`;
  scene.cursor.style.opacity = round(1 - glow);
  const signature = [layers, place, cx, cy, scene.ring.style.cssText, scene.spot.style.cssText, reveal(scene, t)].join("|");
  const picture = [layers, place].join("|");
  return { signature, async paint() {
    if (scene.painted === picture) return;
    const { paint } = scene;
    for (const [file, alpha] of layers) {
      const source = await bitmap(scene, file);
      paint.setTransform(place[2], 0, 0, place[2], place[0], place[1]);
      paint.imageSmoothingQuality = "high";
      paint.globalAlpha = alpha;
      paint.drawImage(source, 0, 0, size.width, size.height);
    }
    scene.painted = picture;
  } };
}

function drawCard(scene, t) {
  if (scene.text.rows) return reveal(scene, t);
  return reveal(scene, t) + [...scene.root.children].map((child, i) => {
    const p = round(out(clamp((t - scene.start - 0.1 - i * 0.14) / 0.6)));
    child.style.cssText = `opacity:${p};transform:translateY(${round((1 - p) * 18, 2)}px)`;
    return p;
  }).join("|");
}

/** Sem `paint`, só calcula a assinatura: é o que o plano de quadros precisa. */
window.at = async (t, paint = true) => {
  const index = Math.max(0, scenes.findLastIndex((scene) => scene.start <= t + 1e-6)), scene = scenes[index];
  for (const other of scenes) other.root.style.visibility = other === scene ? "visible" : "hidden";
  // Entrada e saída curtas sobre o mesmo fundo; o primeiro quadro do vídeo já nasce pintado de fundo claro.
  const opacity = round(Math.min(clamp((t - scene.start) / 0.3), index === scenes.length - 1 ? 1 : clamp((scene.end - t) / 0.25)));
  scene.root.style.opacity = opacity;
  const body = scene.card ? { signature: drawCard(scene, t) } : drawApp(scene, t);
  if (paint) await body.paint?.();
  const cue = captions.find((c) => c.start <= t && t < c.end);
  document.querySelector("#caption p").textContent = cue?.lines.join("\n") ?? "";
  return [scene.id, opacity, body.signature, cue?.start].join("#");
};
