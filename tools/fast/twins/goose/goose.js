"use strict";
// Independent JavaScript implementations. Every integer stays exact;
// imul explicitly supplies the low 31 bits of the 1103515245 LCG products.
const next31 = value => (Math.imul(value, 1103515245) + 12345) & 0x7fffffff;
const workloads = {
  sum() {
    let total = 0;
    for (let value = 1; value <= 10000000; value++) total += value;
    return total;
  },
  push() {
    const values = [];
    for (let value = 0; value < 200000; value++) values.push(value);
    let total = 0;
    for (const value of values) total += value;
    return total;
  },
  strlist() {
    let value = "";
    for (let index = 0; index < 2000; index++) value += "0123456789abcdef0123456789abcdef";
    return value.length;
  },
  records() {
    const values = new Float64Array(10000);
    for (let index = 0; index < values.length; index++) values[index] = (index * 2654435761) % 1000003;
    let total = 0;
    for (let index = 0; index < values.length; index++) total += values[index] * (index % 7 + 1);
    return total;
  },
  tree() {
    const node = depth => depth === 0 ? 1 : 1 + node(depth - 1) + node(depth - 1);
    let total = 0;
    for (let index = 0; index < 1024; index++) total += node(10);
    return total;
  },
  interp() {
    const program = new Uint8Array([1, 2, 3, 0]);
    let accumulator = 0, position = 0;
    for (let index = 0; index < 1000000; index++) {
      const opcode = program[position];
      if (opcode === 1) accumulator += 3;
      if (opcode === 2) accumulator += 5;
      if (opcode === 3) accumulator += 7;
      if (++position >= 3) position = 0;
    }
    return accumulator;
  },
  graph() {
    const count = 20000, seen = new Uint8Array(count), queue = [0];
    let head = 0, visited = 0;
    seen[0] = 1;
    while (head < queue.length) {
      const current = queue[head++];
      visited++;
      for (const neighbor of [(current + 1) % count, (current * 7 + 3) % count]) {
        if (!seen[neighbor]) { seen[neighbor] = 1; queue.push(neighbor); }
      }
    }
    return visited;
  },
  words() {
    const data = new Uint8Array(262144), counts = new Float64Array(26);
    for (let index = 0; index < data.length; index++) data[index] = index % 7 === 6 ? 32 : 97 + index % 26;
    for (const character of data) if (character >= 97) counts[character - 97]++;
    let total = 0;
    for (let index = 0; index < 26; index++) total += counts[index] * (index + 1);
    return total;
  },
  particles() {
    const positions = new Float64Array(1024), velocities = new Float64Array(1024);
    for (let index = 0; index < 1024; index++) { positions[index] = index * 977; velocities[index] = 3 + index % 11; }
    for (let step = 0; step < 200; step++) for (let index = 0; index < 1024; index++) {
      let value = positions[index] + velocities[index];
      if (value > 1000000000) value %= 1000000007;
      positions[index] = value;
    }
    let total = 0;
    for (const value of positions) total += value % 1000;
    return total;
  },
  sexp() {
    let depth = 0, peak = 0, nodes = 0;
    for (const character of "((a(b(c(d(e))))) ((f)(g)) (h(i(j))))") {
      if (character === "(") { depth++; nodes++; peak = Math.max(peak, depth); }
      if (character === ")") depth--;
    }
    return `${nodes}\n${peak}`;
  },
  lru() {
    const keys = new Int32Array(256).fill(-1), values = new Int32Array(256);
    let hits = 0, sequence = 12345;
    for (let index = 0; index < 200000; index++) {
      sequence = next31(sequence);
      const key = Math.floor(sequence / 65536) % 1024, slot = key % 256;
      if (keys[slot] === key) { hits++; values[slot]++; }
      else { keys[slot] = key; values[slot] = 1; }
    }
    return hits;
  },
  scene() {
    let lit = 0;
    for (let y = 0; y < 240; y++) for (let x = 0; x < 320; x++) {
      const dx = x - 160, dy = y - 120;
      if (dx * dx + dy * dy < 10000) lit++;
    }
    return lit;
  },
  calc() {
    let value = 1;
    for (let index = 0; index < 2000000; index++) value = (value * 1664525 + 1013904223) % 1000000007;
    return value;
  },
  bintrees() {
    const left = [], right = [], keys = [];
    let sequence = 7;
    for (let index = 0; index < 20000; index++) {
      sequence = next31(sequence);
      const value = sequence % 100003;
      if (!keys.length) { keys.push(value); left.push(-1); right.push(-1); continue; }
      let current = 0;
      while (true) {
        const links = value < keys[current] ? left : right;
        const following = links[current];
        if (following >= 0) { current = following; continue; }
        links[current] = keys.length;
        keys.push(value); left.push(-1); right.push(-1);
        break;
      }
    }
    return keys.length;
  },
  respond() {
    let value = 1;
    for (let index = 0; index < 5000000; index++) { value = next31(value); if (value % 3 === 0) value += 7; }
    return value;
  },
  blur() {
    const width = 256, height = 256, values = new Int32Array(width * height), output = new Int32Array(values.length);
    for (let index = 0; index < values.length; index++) values[index] = index % 251;
    for (let pass = 0; pass < 3; pass++) {
      for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
        const index = y * width + x;
        let total = values[index];
        if (x > 0) total += values[index - 1];
        if (x < width - 1) total += values[index + 1];
        output[index] = Math.floor(total / 3);
      }
      values.set(output);
    }
    let total = 0;
    for (const value of values) total += value % 1000;
    return total;
  }
};
const name = process.argv[2];
if (process.argv.length !== 3 || !Object.hasOwn(workloads, name)) { console.error("supply one canonical Goose workload name"); process.exit(2); }
console.log(workloads[name]());
