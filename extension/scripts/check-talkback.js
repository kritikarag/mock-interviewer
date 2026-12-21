// Checks talk-back without VS Code: what gets read aloud, and that this computer's speech tool really
// produces speech (written to a .wav/.aiff file, since a test machine may have no speakers).
// Run on each OS (macOS, Windows, Linux): node scripts/check-talkback.js
const assert = require('assert');
const fs = require('fs'), os = require('os'), path = require('path');
const { speakable } = require('../out/speakable.js');
const { SystemVoice } = require('../out/systemvoice.js');

const cases = [
  ['Good question. Yes, it can be empty.', 'Good question. Yes, it can be empty.'],
  ['Try this:\n```python\nfor i in range(n):\n    total += xs[i]\n```\nWhat is the cost?', 'Try this: (see the code in the panel) What is the cost?'],
  ['Call `total(xs)` with an **empty** list.', 'Call total(xs) with an empty list.'],
  ['## Hint\n- Think about *edge cases*\n- See https://example.com/x', 'Hint. Think about edge cases. See the link in the panel'],
  ['Use `def total(xs: list[int]) -> int: return sum(x for x in xs if x)` here.', 'Use (see the code in the panel) here.'],
  ['Then total_pages is 0, and has_prev and has_next are both False.', 'Then total pages is 0, and has prev and has next are both False.'],
  ['That is _really_ important, and __so is this__.', 'That is really important, and so is this.'],
  ['', ''],
];
for (const [input, want] of cases) assert.strictEqual(speakable(input), want, JSON.stringify(input));
console.log(`speakable: ${cases.length} cases OK`);

(async () => {
  const v = new SystemVoice();
  const tool = await v.find();
  console.log(`speech tool on ${process.platform}: ${tool ? tool.cmd : 'none'}`);
  if (!tool) {
    if (process.env.REQUIRE_SPEECH) throw new Error('no speech tool found');
    console.log('skipping speech check: ' + SystemVoice.installHint());
    return;
  }
  const voices = await v.voices();
  console.log(`voices: ${voices.length} (${voices.slice(0, 5).join(', ')})`);
  const ext = process.platform === 'darwin' ? '.aiff' : '.wav';
  const out = path.join(os.tmpdir(), `mi-talkback${ext}`);
  fs.rmSync(out, { force: true });
  const text = "Good question. Yes, the list can be empty, and then you return zero. What's your plan?";
  for (const [rate, voice] of [[1, ''], [1.25, voices[0] || ''], [0.85, '']]) {
    const t0 = Date.now();
    const r = await v.speak(text, rate, voice, out);
    assert.ok(r.ok, `speak failed: ${r.error}`);
    if (tool.cmd !== 'spd-say') {
      const size = fs.statSync(out).size;
      assert.ok(size > 20000, `audio file too small: ${size} bytes`);
      console.log(`rate ${rate}${voice ? ' voice ' + voice : ''}: ${size} bytes of audio in ${Date.now() - t0} ms`);
      fs.rmSync(out, { force: true });
    }
  }
  // stop() ends speech that is still going
  const long = 'This is a long answer that keeps going. '.repeat(30);
  const p = v.speak(long, 1, '', process.env.SPEAK_OUT_LOUD ? undefined : out);
  await new Promise((r) => setTimeout(r, 300));
  const t1 = Date.now(); v.stop(); const r2 = await p;
  assert.ok(Date.now() - t1 < 3000, 'stop() did not end speech quickly');
  console.log(`stop: ended in ${Date.now() - t1} ms (${JSON.stringify(r2)})`);
  // Text is passed on stdin, so shell characters are just read out, never run.
  const marker = path.join(os.tmpdir(), 'mi-injected');
  fs.rmSync(marker, { force: true });
  await v.speak(`hello"; touch ${marker}; echo "$(touch ${marker})\` & type nul > ${marker}`, 1, '', out);
  assert.ok(!fs.existsSync(marker), 'text was run as a command');
  console.log('text with shell characters is spoken, not run');
  fs.rmSync(out, { force: true });
})().catch((e) => { console.error(e); process.exit(1); });
