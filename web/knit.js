"use strict";
// Draws the sweater: every stitch is a crooked V of yarn, and every patch is felt sewn on by hand.
// The mistakes (wrong yarn, a slipped pattern, an upside-down tree, a darn) are on purpose.

const YARN = {
  r: "#b3202c", R: "#a02a3c", g: "#2f5a35", m: "#d99a1c", p: "#e58aa6", t: "#2f9a94",
  c: "#efe2c4", v: "#6b3a6e", o: "#d9581f", b: "#4b2e20",
};

// Pattern bands, one letter per stitch, repeated sideways. "." is the background yarn.
const BANDS = [
  { ground: "g", rows: ["c.c.c.c.c.c.", ".c.c.c.c.c.c"] },
  { ground: "r", rows: ["............", "......m.....", ".....ggg....", "....ggggg...", "...ggggggg..", "....ggggg...",
    "..ggggggggg.", ".ggggggggggg", "......b.....", "............"] },
  { ground: "m", rows: ["v...v...v...", ".v.v.v.v.v.v", "..v...v...v."] },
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

function knit(canvas, width, height, size, colorAt, seed) {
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
      stitch(pen, x, y, size, YARN[colorAt(column, row)], wobble);
    }
  }
  return pen;
}

const ROWS = BANDS.flatMap((band, index) => band.rows.map((row, at) => ({ ...band, index, row, at })));

function bodyColor(column, row) {
  const round = Math.floor(row / ROWS.length);
  const { ground, index, row: chart, at, rows } = ROWS[((row % ROWS.length) + ROWS.length) % ROWS.length];
  if (column > 17 && column < 23 && row > 31 && row < 36) return "o";              // darned with the wrong yarn
  let line = chart;
  if (index === 1 && Math.floor(column / 12) % 7 === 3) line = rows[rows.length - 1 - at];   // upside-down tree
  const slip = index === 5 && column > 60 ? 5 : index === 3 && round % 2 ? 3 : 0;  // lost count, kept going
  const mark = line[(column + slip) % line.length];
  if (mark === ".") return ground === "r" && column % 41 === 7 && at === 4 ? "t" : ground;
  return mark;
}

function pompom(pen, x, y, radius, color, wobble) {
  for (let hair = 0; hair < 150; hair++) {
    const angle = wobble(Math.PI);
    const reach = radius * (0.72 + wobble(0.3));
    strand(pen, shade(color, wobble(34)), 2.2, [x + wobble(3), y + wobble(3)],
      [x + Math.cos(angle) * reach, y + Math.sin(angle) * reach]);
  }
}

function drawTitle() {
  const canvas = document.getElementById("title-knit");
  const { offsetWidth: width, offsetHeight: height } = canvas.parentElement;
  const narrow = width < 1100;                       // same limit as style.css
  const size = narrow ? Math.max(5, Math.min(8, (width - 24) / 50)) : Math.min(11, (width - 420) / 66);
  const lit = new Map();
  let column = narrow ? 2 : Math.ceil(170 / size), row = narrow ? 3 : 4;
  for (const [index, letter] of [..."EL MAYORDOMO"].entries()) {
    if (letter === " ") {
      if (narrow) { column = 2; row += 10; } else column += 3;
      continue;
    }
    const drop = [0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 2][index] || 0;                 // the last O slipped
    LETTERS[letter].forEach((line, down) => [...line].forEach((mark, across) => {
      if (mark === "#") lit.set(`${column + across},${row + down + drop}`, "mcpomcp"[index % 7]);
    }));
    column += LETTERS[letter][0].length + 1;
  }
  const lastRow = Math.floor(height / (size * 0.82));
  const pen = knit(canvas, width, height, size, (across, down) => {
    if (down > lastRow - 4) return Math.floor(across / 2) % 2 ? "v" : "o";         // ribbing at the hem
    if (down < 2) return across % 3 ? "g" : "p";
    return lit.get(`${across},${down}`) || "g";
  }, 7);
  const wobble = wobbler(5);
  const colors = ["m", "p", "r", "c", "t", "o"];
  for (let at = 0, x = 26; x < width; at++, x += 88 + wobble(16)) {
    const y = height - 13 + wobble(5);
    pompom(pen, x, y, 14 + wobble(4), YARN[colors[at % colors.length]], wobble);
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
  knit(canvas, width, Math.floor(rows.length * size * 0.82), size, (column, row) => {
    const line = rows[Math.max(0, Math.min(rows.length - 1, row))];
    if (typeof line === "string") {
      const mark = line[(column + (column > 70 ? 1 : 0)) % line.length];              // lost count here too
      return mark === "." ? "v" : mark;
    }
    const place = Math.floor(column / 13), across = column % 13;
    const isTree = (place + line.shift) % 2 === 0;
    let at = line.at;
    if (isTree && place % 9 === 4) at = TREE.length - 1 - at;                           // upside-down tree
    if (place % 7 === 5) at -= 1;                                                       // sits one row too low
    const mark = ((isTree ? TREE : FLAKE)[at] || "")[across] || ".";
    if (mark === ".") return column % 53 === 20 && line.at === 6 ? "o" : ground(row);   // a stray orange stitch
    return isTree && mark === "g" && ground(row) === "g" ? "p" : mark;
  }, seed);
}

function drawBody() {
  const canvas = document.getElementById("body-knit");
  const pen = knit(canvas, window.innerWidth, window.innerHeight + 90, 11, bodyColor, 3);
  strand(pen, YARN.t, 3.5, [250, 300], [300, 345], [262, 392]);                    // a loose end nobody wove in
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
  const width = element.offsetWidth + 20, height = element.offsetHeight + 20;
  const key = `${width}x${height}`;
  if (canvas.dataset.key === key) return;
  canvas.dataset.key = key;
  const pen = prepare(canvas, width, height);
  const wobble = wobbler(index * 97 + 11);
  const [felt, thread] = (element.dataset.felt || "c r").split(" ");
  const small = element.offsetHeight < 90;
  const slack = small ? 2.5 : 5;

  const corners = [[10, 10], [width - 10, 10], [width - 10, height - 10], [10, height - 10]]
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
  pen.fill();
  pen.strokeStyle = shade(YARN[felt], -40);
  pen.lineWidth = 1.5;
  pen.stroke();

  for (let fiber = 0; fiber < (width * height) / 420; fiber++) {                    // fuzz
    const x = width / 2 + wobble(width / 2 - 16), y = height / 2 + wobble(height / 2 - 16);
    strand(pen, shade(YARN[felt], wobble(13)), 0.8, [x, y], [x + wobble(7), y + wobble(7)]);
  }

  const middle = [width / 2, height / 2];
  const gap = small ? 13 : 19;
  let count = 0;
  edge.forEach(([x, y], at) => {
    const [nextX, nextY] = edge[(at + 1) % edge.length];
    const length = Math.hypot(nextX - x, nextY - y);
    for (let along = gap / 2; along < length; along += gap + wobble(3)) {
      if (++count % 23 === 0) continue;                                             // missed one
      const px = x + ((nextX - x) * along) / length, py = y + ((nextY - y) * along) / length;
      const sideways = Math.abs(nextX - x) > Math.abs(nextY - y);
      const inward = sideways ? [0, Math.sign(middle[1] - py)] : [Math.sign(middle[0] - px), 0];
      const deep = (small ? 6 : 10) + wobble(2.5), lean = 3 + wobble(3);
      const start = [px - inward[0] * 4 + (sideways ? lean : 0), py - inward[1] * 4 + (sideways ? 0 : lean)];
      const end = [px + inward[0] * deep - (sideways ? lean : 0), py + inward[1] * deep - (sideways ? 0 : lean)];
      strand(pen, "rgb(40 20 10 / .3)", 3, [start[0] + 1, start[1] + 1.5], [end[0] + 1, end[1] + 1.5]);
      strand(pen, shade(YARN[thread], wobble(14)), small ? 2.2 : 3, start, end);
    }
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
