// Line and block coverage for a script that ran inside a vm context.
// Node's --experimental-test-coverage ignores vm scripts; NODE_V8_COVERAGE does not.
//   NODE_V8_COVERAGE=<dir> node --test
//   node scripts/coverage.mjs <dir> <absolute script path>
// Dependency-free: reads the V8 coverage JSON directly.
import { readFileSync, readdirSync } from 'node:fs';
import { basename } from 'node:path';

const [dir, target] = process.argv.slice(2);
if (!dir || !target) {
  console.error('usage: node scripts/coverage.mjs <v8-coverage-dir> <script-path>');
  process.exit(2);
}

const wanted = basename(target);
const text = readFileSync(target, 'utf8');
const totalLines = text.split(/\r?\n/).length;

const scripts = [];
for (const file of readdirSync(dir)) {
  if (!file.startsWith('coverage-') || !file.endsWith('.json')) continue;
  const data = JSON.parse(readFileSync(`${dir}/${file}`, 'utf8'));
  for (const script of Object.values(data.result || {})) {
    if (script.url && script.url.endsWith(wanted)) scripts.push(script);
  }
}
if (!scripts.length) {
  console.error(`no coverage found for ${wanted}`);
  process.exit(1);
}

// One outer range per function plus nested block ranges. A line counts as executed
// when the innermost range containing its first character has a non-zero count;
// the outermost range alone would over-report (it spans a whole function body).
// Merge by range identity, keeping the highest count seen in any process:
// taking a range from one run at random would under-report what the suite exercised.
const byRange = new Map();
for (const script of scripts) {
  for (const fn of script.functions || []) {
    for (const r of fn.ranges) {
      const key = `${r.startOffset}:${r.endOffset}`;
      const prev = byRange.get(key);
      if (!prev || r.count > prev.count) byRange.set(key, { start: r.startOffset, end: r.endOffset, count: r.count });
    }
  }
}
const ranges = [...byRange.values()];

const lineStarts = [];
let offset = 0;
for (const line of text.split(/\r?\n/)) {
  lineStarts.push(offset);
  offset += line.length + 1;
}

const executable = new Set();
const covered = new Set();
for (let i = 0; i < lineStarts.length; i++) {
  const at = lineStarts[i];
  let best = null;
  for (const r of ranges) {
    if (at >= r.start && at < r.end && (!best || r.end - r.start < best.end - best.start)) best = r;
  }
  if (!best) continue;
  executable.add(i + 1);
  if (best.count > 0) covered.add(i + 1);
}

let blockRanges = 0;
let blockHit = 0;
for (const r of ranges) {
  blockRanges++;
  if (r.count > 0) blockHit++;
}

const missing = [...executable].filter((l) => !covered.has(l)).sort((a, b) => a - b);
const pct = (a, b) => (b ? Number(((a / b) * 100).toFixed(1)) : 0);
console.log(JSON.stringify({
  script: target,
  lines_in_file: totalLines,
  executable_lines: executable.size,
  covered_lines: covered.size,
  line_pct: pct(covered.size, executable.size),
  uncovered_line_numbers: missing.length > 60 ? [...missing.slice(0, 60), '...'] : missing,
  block_ranges: blockRanges,
  block_ranges_hit: blockHit,
  block_pct: pct(blockHit, blockRanges),
}, null, 2));
