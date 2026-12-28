"use strict";
// Draws the sweater: every stitch is a crooked V of yarn, and every patch is felt sewn on by hand.
// It is ugly on purpose, and so are the mistakes: clashing yarn, slipped patterns, upside-down trees,
// a backwards letter, dropped stitches, darns and scraps. The words always stay on plain felt.

const YARN = {
  r: "#c8102e", R: "#c2185b", g: "#0b6b35", m: "#ffb000", p: "#ff6fae", t: "#00a6a0",
  c: "#f5e6c0", v: "#7b2d8e", o: "#ff5a1f", b: "#4b2e20", l: "#a6d608", w: "#fffdf2",
};

// Pattern bands, one letter per stitch, repeated sideways. "." is the background yarn.
const BANDS = [
  { ground: "g", rows: ["c.c.c.c.c.c.", ".c.c.c.c.c.c"] },
  { ground: "r", rows: ["............", "......m.....", ".....ggg....", "....ggggg...", "...ggggggg..", "....ggggg...",
    "..ggggggggg.", ".ggggggggggg", "......b.....", "............"] },
  { ground: "l", rows: ["v...v...v...", ".v.v.v.v.v.v", "..v...v...v."] },
  { ground: "t", rows: ["............", "..oo...oo...", ".oooo.oooo..", ".ooooooooo..", "..ooooooo...", "...ooooo....",
    "....ooo.....", ".....o......", "............"] },
  { ground: "p", rows: ["g..g..g..g..", "gg.gg.gg.gg.", ".gg.gg.gg.gg"] },
  { ground: "R", rows: ["............", "c...c...c...", ".c..c..c....", "..c.c.c.....", "cccccccccc..", "..c.c.c.....",
    ".c..c..c....", "c...c...c...", "............"] },
  { ground: "c", rows: ["r.r.r.r.r.r.", "............", ".g.g.g.g.g.g"] },
];

const LETTERS = {
  E: ["####", "#...", "#...", "###.", "#...", "#...", "####"], L: ["#...", "#...", "#...", "#...", "#...", "#...", "####"],
  M: ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"], A: [".##.", "#..#", "#..#", "####", "#..#", "#..#", "#..#"],
  Y: ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."], O: [".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."],
  R: ["###.", "#..#", "#..#", "###.", "#.#.", "#..#", "#..#"], D: ["###.", "#..#", "#..#", "#..#", "#..#", "#..#", "###."],
};

// The same seed always gives the same wobble, so the sweater doesn't change between redraws.
function wobbler(seed) {
  let state = seed;
  return (size = 1) => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return (state / 2147483648 - 0.5) * 2 * size;
  };
}

function shade(hex, amount) {
  const parts = [1, 3, 5].map((at) => Math.max(0, Math.min(255, parseInt(hex.slice(at, at + 2), 16) + amount)));
  return `rgb(${parts.join(" ")})`;
}

function prepare(canvas, width, height) {
  const scale = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;
  const pen = canvas.getContext("2d");
  pen.scale(scale, scale);
  pen.lineCap = "round";
  return pen;
}

function strand(pen, color, width, ...points) {
  pen.strokeStyle = color;
  pen.lineWidth = width;
  pen.beginPath();
  pen.moveTo(...points[0]);
  if (points.length === 3) pen.quadraticCurveTo(...points[1], ...points[2]);
  else pen.lineTo(...points[1]);
  pen.stroke();
}

function stitch(pen, x, y, size, color, wobble) {
  const tone = wobble(11);
  for (const side of [-1, 1]) {
    const top = [x + side * size * 0.42 + wobble(0.7), y + wobble(0.7)];
    const bottom = [x + side * size * 0.1, y + size * 0.98 + wobble(0.5)];
    strand(pen, shade(color, tone - 34), size * 0.5, top, bottom);
    strand(pen, shade(color, tone + side * 5), size * 0.38, top, bottom);
  }
  strand(pen, shade(color, tone + 24), 0.8, [x - size * 0.4, y + 1], [x - size * 0.16, y + size * 0.75]);
}

function knit(canvas, width, height, size, colorAt, seed, dropped = () => false) {
  const pen = prepare(canvas, width, height);
  const wobble = wobbler(seed);
  pen.fillStyle = YARN.b;
  pen.fillRect(0, 0, width, height);
  const rowHeight = size * 0.82;
  for (let row = -1; row * rowHeight < height; row++) {
    const sag = wobble(1.5);
    for (let column = 0; column * size < width + size; column++) {
      const x = column * size + Math.sin(row / 9) * 2;
      const y = row * rowHeight + sag + Math.sin(column / 13 + row / 21) * 2.5;
      if (dropped(column, row)) {                                                  // a stitch that ran: only the rung is left
        strand(pen, YARN.c, 1.8, [x - size * 0.6, y + wobble(2)], [x, y + size * 0.6], [x + size * 0.6, y + wobble(2)]);
        continue;
      }
      stitch(pen, x, y, size, YARN[colorAt(column, row)], wobble);
    }
  }
  return pen;
}

const ROWS = BANDS.flatMap((band, index) => band.rows.map((row, at) => ({ ...band, index, row, at })));

function bodyColor(column, row) {
  const round = Math.floor(row / ROWS.length);
  const { ground, index, row: chart, at, rows } = ROWS[((row % ROWS.length) + ROWS.length) % ROWS.length];
  if (column % 47 > 17 && column % 47 < 23 && row % 40 > 31) return (column + row) % 2 ? "l" : "o";   // darned with the wrong yarn
  let line = chart;
  if (index === 1 && Math.floor(column / 12) % 3 === 1) line = rows[rows.length - 1 - at];   // upside-down tree
  const slip = index === 5 && column > 40 ? 5 : index === 3 ? (round * 3 + Math.floor(column / 30)) % 5 : 0;  // lost count, kept going
  const mark = line[(column + slip) % line.length];
  if (mark === ".") return ground === "r" && column % 41 === 7 && at === 4 ? "t" : ground;
  return mark;
}

function pompom(pen, x, y, radius, color, wobble) {
  for (let hair = 0; hair < 100 + radius * 5; hair++) {
    const angle = wobble(Math.PI);
    const reach = radius * (0.72 + wobble(0.3));
    strand(pen, shade(color, wobble(34)), 2.2, [x + wobble(3), y + wobble(3)],
      [x + Math.cos(angle) * reach, y + Math.sin(angle) * reach]);
  }
}

const PARTY = ["m", "p", "l", "c", "t", "o", "r", "v"];

// A scrap of some other garment, sewn on where nothing needed mending.
function scrap(pen, x, y, size, tilt, kind, wobble) {
  const [cloth, print, thread] = [["t", "o", "m"], ["m", "v", "r"], ["p", "g", "c"], ["l", "r", "v"]][kind % 4];
  pen.save();
  pen.translate(x, y);
  pen.rotate(tilt);
  const half = size / 2;
  pen.fillStyle = YARN[cloth];
  pen.fillRect(-half, -half, size, size);
  for (let step = -half + size / 8; step < half; step += size / 4) {
    if (kind % 2) {                                                                  // plaid
      pen.globalAlpha = 0.6;
      strand(pen, YARN[print], size / 11, [step, -half + 2], [step, half - 2]);
      strand(pen, YARN[print], size / 11, [-half + 2, step], [half - 2, step]);
      pen.globalAlpha = 1;
    } else {                                                                         // dots
      for (let dot = -half + size / 8; dot < half; dot += size / 4) {
        strand(pen, YARN[print], size / 9, [step, dot], [step + 0.1, dot + 0.1]);
      }
    }
  }
  for (let along = -half; along <= half; along += 9) {
    for (const side of [-half, half]) {
      strand(pen, YARN[thread], 2.6, [along + wobble(3), side - 5 + wobble(3)], [along + wobble(3), side + 5 + wobble(3)]);
      strand(pen, YARN[thread], 2.6, [side - 5 + wobble(3), along + wobble(3)], [side + 5 + wobble(3), along + wobble(3)]);
    }
  }
  pen.restore();
}

// Christmas lights on a cable that is too long.
function lights(pen, width, top, wobble) {
  const span = 150;
  for (let x = -20, at = 0; x < width; x += span, at++) {
    const sag = 40 + wobble(12);
    strand(pen, "#123d22", 4, [x, top], [x + span / 2, top + sag * 2], [x + span, top]);
    for (let bulb = 0; bulb < 4; bulb++) {
      const part = (bulb + 0.5) / 4;
      const bx = x + span * part, by = top + 4 * part * (1 - part) * sag;
      const color = YARN[PARTY[(at * 4 + bulb) % 6]];
      strand(pen, "#123d22", 8, [bx, by], [bx, by + 5]);
      const lean = wobble(5);
      strand(pen, shade(color, -60), 15, [bx, by + 13], [bx + lean, by + 21]);
      strand(pen, color, 12, [bx, by + 13], [bx + lean, by + 21]);
      strand(pen, YARN.w, 2.5, [bx - 3, by + 12], [bx - 3, by + 17]);
    }
  }
}

function tinsel(pen, width, y, wobble) {
  for (let x = 0; x < width; x += 1.6) {
    const color = Math.floor(x / 90) % 2 ? YARN.m : YARN.l;
    strand(pen, shade(color, wobble(50)), 1.6, [x, y + wobble(3)], [x + wobble(10), y + wobble(11)]);
  }
}

function drawTitle() {
  const canvas = document.getElementById("title-knit");
  const { offsetWidth: width, offsetHeight: height } = canvas.parentElement;
  const narrow = width < 1100;                       // same limit as style.css
  const size = narrow ? Math.max(5, Math.min(8, (width - 24) / 50)) : Math.min(11, (width - 560) / 60);
  const lit = new Map();
  let column = narrow ? 2 : Math.ceil(246 / size), row = narrow ? 3 : 4;
  for (const [index, letter] of [..."EL MAYORDOMO"].entries()) {
    if (letter === " ") {
      if (narrow) { column = 2; row += 10; } else column += 3;
      continue;
    }
    const drop = [0, 2, 0, 0, 1, 0, 2, 0, 1, 0, 1, 2][index];                       // nobody measured
    LETTERS[letter].forEach((line, down) => [...line].forEach((mark, across, all) => {
      const place = index === 7 ? all.length - 1 - across : across;                 // the R is backwards
      const yarn = index === 5 && down > 3 ? "c" : "mcpolmc"[index % 7];            // ran out halfway through a letter
      if (mark === "#") lit.set(`${column + place},${row + down + drop}`, yarn);
    }));
    column += LETTERS[letter][0].length + 1;
  }
  const lastRow = Math.floor(height / (size * 0.82));
  const pen = knit(canvas, width, height, size, (across, down) => {
    if (down > lastRow - 4) return Math.floor(across / 2) % 2 ? "v" : "l";         // ribbing at the hem
    if (down < 2) return across % 3 ? "g" : "p";
    return lit.get(`${across},${down}`) || "g";
  }, 7);
  const wobble = wobbler(5);
  if (width < 380) scrap(pen, width - 34, 28, 34, 0.2, 1, wobble);
  else if (narrow) scrap(pen, width - 62, 46, 54, 0.2, 1, wobble);
  else if (width > 1240) scrap(pen, width - 372, 176, 74, -0.22, 1, wobble);
  for (let at = 0, x = 20; x < width; at++, x += 58 + wobble(14)) {
    pompom(pen, x, height - 18 + wobble(6), 22 + wobble(7), YARN[PARTY[at % PARTY.length]], wobble);
  }
}

const TREE = BANDS[1].rows, FLAKE = BANDS[5].rows;

// A pattern band: zigzag, a row of trees and snowflakes, zigzag. tall adds a second row of motifs.
function drawBand(id, tall, seed) {
  const canvas = document.getElementById(id);
  const width = document.documentElement.clientWidth;
  const size = width < 760 ? 6.5 : 8.5;
  const zigzag = ["m...m...", ".m.m.m.m", "..m...m."];
  const motifs = (shift) => TREE.map((_, at) => ({ at, shift }));
  const rows = [..."pp", ...zigzag, ...motifs(0), ...(tall ? ["tctc", "ctct", ...motifs(1)] : []), ...zigzag, ..."pp"];
  const ground = (row) => (tall && row > 16 ? "g" : "r");
  const height = Math.floor(rows.length * size * 0.82);
  const pen = knit(canvas, width, height, size, (column, row) => {
    const line = rows[Math.max(0, Math.min(rows.length - 1, row))];
    if (typeof line === "string") {
      const mark = line[(column + Math.floor(column / 26)) % line.length];           // lost count, again and again
      return mark === "." ? (row > 10 ? "t" : "v") : mark;
    }
    const place = Math.floor(column / 13), across = column % 13;
    const isTree = (place + line.shift) % 2 === 0;
    let at = line.at;
    if (isTree && place % 4 === 2) at = TREE.length - 1 - at;                           // upside-down tree
    if (place % 5 === 3) at -= 2;                                                       // sits two rows too low
    const mark = ((isTree ? TREE : FLAKE)[at] || "")[across] || ".";
    if (mark === ".") return column % 53 === 20 && line.at === 6 ? "o" : ground(row);   // a stray orange stitch
    if (isTree && mark === "g") return ground(row) === "g" ? "p" : "gglg"[place % 4];
    return !isTree && place % 4 === 1 ? "p" : mark;
  }, seed, (column, row) => column % 61 === 33 && row > 3 && row < rows.length - 4);
  const wobble = wobbler(seed + 1);
  if (tall) {
    for (let x = 90, at = 0; x < width - 40; x += 330, at++) scrap(pen, x, height * 0.55, 62 + wobble(10), wobble(0.35), at, wobble);
    for (let x = 14, at = 3; x < width; x += 52 + wobble(12), at++) pompom(pen, x, 14, 17 + wobble(5), YARN[PARTY[at % PARTY.length]], wobble);
  } else lights(pen, width, 8, wobble);
  tinsel(pen, width, height - 9, wobble);
}

function drawBody() {
  const canvas = document.getElementById("body-knit");
  const pen = knit(canvas, window.innerWidth, window.innerHeight + 90, 11, bodyColor, 3);
  for (const [x, y, yarn] of [[250, 300, "l"], [30, 520, "w"], [900, 640, "p"]]) {       // loose ends nobody wove in
    strand(pen, YARN[yarn], 4, [x, y], [x + 50, y + 45], [x + 12, y + 92]);
  }
}

// Cuts a crooked piece of felt to fit behind an element and sews it on.
function sew(element, index) {
  let canvas = element.querySelector(":scope > canvas.felt");
  if (!canvas) {
    canvas = document.createElement("canvas");
    canvas.className = "felt";
    canvas.setAttribute("aria-hidden", "true");
    element.prepend(canvas);
    element.classList.add("sewn");
  }
  const panel = element.matches(".patch, .orders"), stop = element.id === "detente";
  const room = panel ? 26 : stop ? 16 : 10;                                           // how far the felt may stick out
  canvas.style.top = canvas.style.left = `${-room}px`;
  const width = element.offsetWidth + room * 2, height = element.offsetHeight + room * 2;
  const key = `${width}x${height}`;
  if (canvas.dataset.key === key) return;
  canvas.dataset.key = key;
  const pen = prepare(canvas, width, height);
  const wobble = wobbler(index * 97 + 11);
  let [felt, thread] = (element.dataset.felt || "c r").split(" ");
  if (felt === "c" && element.tagName === "BUTTON") felt = "w";                      // so it stands out from the cream felt
  const small = element.offsetHeight < 90;
  const slack = panel ? 6 : 2.5;

  const corners = [[room, room], [width - room, room], [width - room, height - room], [room, height - room]]
    .map(([x, y]) => [x + wobble(slack), y + wobble(slack)]);
  const edge = [];
  corners.forEach(([x, y], at) => {
    const [nextX, nextY] = corners[(at + 1) % 4];
    const pieces = Math.max(2, Math.round(Math.hypot(nextX - x, nextY - y) / 46));
    for (let piece = 0; piece < pieces; piece++) {
      const part = piece / pieces;
      edge.push([x + (nextX - x) * part + wobble(slack / 2), y + (nextY - y) * part + wobble(slack / 2)]);
    }
  });
  pen.fillStyle = YARN[felt];
  pen.lineJoin = "round";
  pen.beginPath();
  edge.forEach((point) => pen.lineTo(...point));
  pen.closePath();
  if (stop) {                                                                        // a white rim, so nothing else looks like it
    pen.strokeStyle = YARN.w;
    pen.lineWidth = 22;
    pen.stroke();
  }
  pen.fill();
  pen.strokeStyle = element.tagName === "BUTTON" ? YARN.b : shade(YARN[felt], -40);
  pen.lineWidth = element.tagName === "BUTTON" ? 2 : 1.5;
  pen.stroke();

  for (let fiber = 0; fiber < (width * height) / 420; fiber++) {                    // fuzz
    const x = width / 2 + wobble(width / 2 - room - 6), y = height / 2 + wobble(height / 2 - room - 6);
    strand(pen, shade(YARN[felt], wobble(13)), 0.8, [x, y], [x + wobble(7), y + wobble(7)]);
  }

  const middle = [width / 2, height / 2];
  const gap = small ? 13 : 19;
  let count = 0;
  edge.forEach(([x, y], at) => {
    const [nextX, nextY] = edge[(at + 1) % edge.length];
    const length = Math.hypot(nextX - x, nextY - y);
    for (let along = gap / 2; along < length; along += gap + wobble(3)) {
      if (++count % 11 === 0) continue;                                             // missed one
      const yarn = panel && count % 60 > 38 ? "mlpt"[index % 4] : thread;              // ran out of thread, used another
      const px = x + ((nextX - x) * along) / length, py = y + ((nextY - y) * along) / length;
      const sideways = Math.abs(nextX - x) > Math.abs(nextY - y);
      const inward = sideways ? [0, Math.sign(middle[1] - py)] : [Math.sign(middle[0] - px), 0];
      const tidy = !panel;                                                          // near words, stitch shorter
      const deep = tidy ? 5 + wobble(2.5) : 10 + wobble(4), lean = tidy ? 3 + wobble(3) : 4 + wobble(7);
      const start = [px - inward[0] * 4 + (sideways ? lean : 0), py - inward[1] * 4 + (sideways ? 0 : lean)];
      const end = [px + inward[0] * deep - (sideways ? lean : 0), py + inward[1] * deep - (sideways ? 0 : lean)];
      strand(pen, "rgb(40 20 10 / .3)", 3, [start[0] + 1, start[1] + 1.5], [end[0] + 1, end[1] + 1.5]);
      strand(pen, shade(YARN[yarn], wobble(14)), small ? 2.2 : 3.4, start, end);
    }
  });
  if (!panel) return;
  if (element.matches(".patch")) {
    const tight = element.offsetWidth < 320;                                          // keep off the heading
    scrap(pen, width - room - (tight ? 12 : 34), room + (tight ? 10 : 26), tight ? 30 : 50, wobble(0.4), index, wobble);
  }
  corners.forEach(([x, y], at) => {
    if (at !== 1 || !element.matches(".patch")) pompom(pen, x, y, 17 + wobble(4), YARN[PARTY[(at * 3 + index) % PARTY.length]], wobble);
  });
}

function sewAll() {
  document.querySelectorAll("[data-felt]").forEach(sew);
}

function knitEverything() {
  drawTitle();
  drawBand("band-top", false, 21);
  drawBand("band-bottom", true, 33);
  drawBody();
  sewAll();
}

let lastWidth = 0;
window.addEventListener("resize", () => {
  if (window.innerWidth === lastWidth) return;      // phones "resize" while scrolling
  lastWidth = window.innerWidth;
  knitEverything();
});
new ResizeObserver(sewAll).observe(document.querySelector("main"));
document.fonts.ready.then(() => { lastWidth = window.innerWidth; knitEverything(); });
