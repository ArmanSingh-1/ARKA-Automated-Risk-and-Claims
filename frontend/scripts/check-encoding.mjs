// Fails when source files contain "mojibake": UTF-8 text that was decoded as Windows-1252
// and saved again (e.g. "Â°C", "â€”", "â‚¹"). Run: npm run check:encoding
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, extname } from 'node:path'

const ROOT = new URL('../src/', import.meta.url).pathname
const EXT = new Set(['.js', '.jsx', '.css', '.html'])
// A lead byte (Â Ã â ð) rendered as Latin-1 / cp1252 text, followed by a continuation char.
const MOJIBAKE = /[\u00c2\u00c3\u00e2\u00f0][\u0080-\u00bf\u20ac\u2020-\u2122\u0152\u0153\u0160\u0161\u017d\u017e\u0178\u0192\u02c6\u02dc]|\ufffd/

let bad = 0
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) { walk(p); continue }
    if (!EXT.has(extname(p))) continue
    readFileSync(p, 'utf8').split('\n').forEach((line, i) => {
      if (MOJIBAKE.test(line)) { console.error(`${p}:${i + 1}: ${line.trim().slice(0, 100)}`); bad++ }
    })
  }
}
walk(ROOT)
if (bad) { console.error(`\n${bad} line(s) with broken UTF-8. Re-save the file as UTF-8.`); process.exit(1) }
console.log('encoding OK')
