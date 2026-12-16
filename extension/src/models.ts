// Answers the Python core's "llm.complete" requests using vscode.lm.
// Any model the user has in VS Code works: Copilot, BYOK keys (Anthropic,
// OpenAI, Gemini, Azure...), custom endpoints, local models, provider extensions.
import * as vscode from 'vscode';

type Role = 'interviewer' | 'grader' | 'generator';
// The generator writes whole challenges in one go, so it shares the grader's (strongest) model.
const key = (role: Role) => `mockInterviewer.model.${role === 'generator' ? 'grader' : role}`;

async function resolve(ctx: vscode.ExtensionContext, role: Role): Promise<vscode.LanguageModelChat> {
  const all = await vscode.lm.selectChatModels();
  if (all.length === 0) {
    throw new Error('No language models available. Sign in to Copilot or add a model via "Chat: Manage Language Models".');
  }
  const saved = ctx.globalState.get<string>(key(role));
  return all.find((m) => m.id === saved) ?? all.find((m) => m.vendor === 'copilot') ?? all[0];
}

function toMessages(system: string, wire: any[]): vscode.LanguageModelChatMessage[] {
  // vscode.lm has no system role, so the system prompt goes first as a user message.
  const out = [vscode.LanguageModelChatMessage.User(system)];
  for (const m of wire) {
    if (m.role === 'user') out.push(vscode.LanguageModelChatMessage.User(m.text));
    else if (m.role === 'assistant') {
      const parts: (vscode.LanguageModelTextPart | vscode.LanguageModelToolCallPart)[] = [];
      if (m.text) parts.push(new vscode.LanguageModelTextPart(m.text));
      for (const c of m.toolCalls ?? []) parts.push(new vscode.LanguageModelToolCallPart(c.id, c.name, c.input));
      out.push(vscode.LanguageModelChatMessage.Assistant(parts));
    } else if (m.role === 'tool') {
      out.push(vscode.LanguageModelChatMessage.User(
        m.results.map((r: any) => new vscode.LanguageModelToolResultPart(r.id, [new vscode.LanguageModelTextPart(r.content)])),
      ));
    }
  }
  return out;
}

export async function complete(ctx: vscode.ExtensionContext, p: any) {
  const model = await resolve(ctx, p.role);
  const response = await model.sendRequest(toMessages(p.system, p.messages), {
    justification: 'Mock Interviewer uses a language model to write your question, run your interview and grade it.',
    tools: p.tools?.length ? p.tools : undefined,
  });
  let text = '';
  const toolCalls: { id: string; name: string; input: object }[] = [];
  for await (const part of response.stream) {
    if (part instanceof vscode.LanguageModelTextPart) text += part.value;
    else if (part instanceof vscode.LanguageModelToolCallPart) toolCalls.push({ id: part.callId, name: part.name, input: part.input });
  }
  return { text, toolCalls, model: `${model.name} (${model.vendor})` };
}

export async function pickModel(ctx: vscode.ExtensionContext) {
  const all = await vscode.lm.selectChatModels();
  if (all.length === 0) {
    const open = 'Manage language models';
    if ((await vscode.window.showWarningMessage('No language models found. Sign in to Copilot or add your own model.', open)) === open) {
      await vscode.commands.executeCommand('workbench.action.quickOpen', '>Chat: Manage Language Models');
    }
    return;
  }
  const role = await vscode.window.showQuickPick(
    [
      { label: 'Interviewer', description: 'Called often during the session; a fast model is fine', role: 'interviewer' as Role },
      { label: 'Grader and question writer', description: 'Writes each question and grades you at the end; use your strongest model', role: 'grader' as Role },
    ],
    { placeHolder: 'Choose a model for which role?' },
  );
  if (!role) return;
  const current = ctx.globalState.get<string>(key(role.role));
  const pick = await vscode.window.showQuickPick(
    all.map((m) => ({ label: m.name, description: `${m.vendor} · ${m.family}${m.id === current ? ' · current' : ''}`, id: m.id })),
    { placeHolder: `Model for the ${role.label.toLowerCase()}` },
  );
  if (pick) {
    await ctx.globalState.update(key(role.role), pick.id);
    vscode.window.showInformationMessage(`${role.label} will use ${pick.label}.`);
  }
}
