// Run with Electron (the browser engine VS Code is built on): npx electron scripts/check-panel-voices.js
// Reports whether the panel's browser speech has voices on this computer, and whether speaking actually starts
// and finishes. If it has none (common on Linux), talk-back uses the system speech tool instead
// (scripts/check-talkback.js checks that one).
const { app, BrowserWindow } = require('electron');
app.whenReady().then(async () => {
  const win = new BrowserWindow({ show: false });
  await win.loadURL('data:text/html,<html><body>voices</body></html>');
  const result = await win.webContents.executeJavaScript(`new Promise((resolve) => {
    const s = window.speechSynthesis;
    const finish = (r) => resolve(r);
    const go = () => {
      const voices = s.getVoices().map((v) => v.name + ' (' + v.lang + ')');
      if (!voices.length) return finish({ voices, spoke: false });
      const u = new SpeechSynthesisUtterance('Good question. Yes, the list can be empty.');
      const t0 = Date.now(); let started = false;
      u.onstart = () => { started = true; };
      u.onend = () => finish({ voices, spoke: true, started, ms: Date.now() - t0 });
      u.onerror = (e) => finish({ voices, spoke: false, started, error: e.error });
      s.speak(u);
      setTimeout(() => finish({ voices, spoke: false, started, error: 'timeout' }), 20000);
    };
    if (s.getVoices().length) go(); else { s.onvoiceschanged = go; setTimeout(go, 3000); }
  })`);
  console.log(`Electron ${process.versions.electron} on ${process.platform}: ${result.voices.length} voices` +
    ` (${result.voices.slice(0, 4).join(', ')})`);
  console.log(JSON.stringify({ ...result, voices: undefined }));
  if (process.env.REQUIRE_PANEL_VOICES && !(result.voices.length && result.spoke)) { console.error('panel voices did not speak'); app.exit(1); return; }
  app.exit(0);
});
