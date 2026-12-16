// Test-only language model provider: writes each request to $BRIDGE (default /home/user/e2e/ui/bridge)
// in the same format as fakeext.py, and streams back whatever a real model writes to the resp file.
const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const DIR = process.env.BRIDGE || '/tmp/mi-ui/bridge';
let n = 0;
function partText(p) { return p instanceof vscode.LanguageModelTextPart ? p.value : ''; }
function convert(messages) {
  const out = [];
  messages.forEach((m, i) => {
    const parts = m.content || [];
    const text = parts.map(partText).join('');
    const calls = parts.filter((p) => p instanceof vscode.LanguageModelToolCallPart).map((p) => ({ id: p.callId, name: p.name, input: p.input }));
    const results = parts.filter((p) => p instanceof vscode.LanguageModelToolResultPart)
      .map((p) => ({ id: p.callId, content: (p.content || []).map(partText).join('') }));
    if (results.length) out.push({ role: 'tool', results });
    else if (m.role === vscode.LanguageModelChatMessageRole.Assistant) out.push({ role: 'assistant', text, toolCalls: calls });
    else out.push({ role: 'user', text });
  });
  return out;
}
exports.activate = (ctx) => {
  fs.mkdirSync(DIR, { recursive: true });
  n = fs.readdirSync(DIR).filter((f) => f.startsWith('req-')).length;
  ctx.subscriptions.push(vscode.lm.registerLanguageModelChatProvider('bridge', {
    provideLanguageModelChatInformation: async () => [{
      id: 'bridge-model', name: 'Bridge model', family: 'bridge', version: '1', tooltip: 'real model via files',
      maxInputTokens: 200000, maxOutputTokens: 32000, capabilities: { toolCalling: true, imageInput: false },
    }],
    provideLanguageModelChatResponse: async (model, messages, options, progress, token) => {
      const conv = convert(messages);
      const system = conv.length && conv[0].role === 'user' ? conv.shift().text : '';
      const id = String(++n).padStart(4, '0');
      const req = path.join(DIR, `req-${id}.json`), resp = path.join(DIR, `resp-${id}.json`);
      fs.writeFileSync(req, JSON.stringify({ role: 'vscode', system, messages: conv,
        tools: (options.tools || []).map((t) => ({ name: t.name, description: t.description, inputSchema: t.inputSchema })) }, null, 1));
      while (!fs.existsSync(resp)) {
        if (token.isCancellationRequested) return;
        await new Promise((r) => setTimeout(r, 500));
      }
      await new Promise((r) => setTimeout(r, 300));
      const out = JSON.parse(fs.readFileSync(resp, 'utf8'));
      if (out.text) progress.report(new vscode.LanguageModelTextPart(out.text));
      for (const c of out.toolCalls || []) progress.report(new vscode.LanguageModelToolCallPart(c.id, c.name, c.input || {}));
    },
    provideTokenCount: async (model, text) => Math.ceil((typeof text === 'string' ? text : JSON.stringify(text)).length / 4),
  }));
};
