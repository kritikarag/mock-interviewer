// Voice input for the interview panel.
//
// Extensions can't reach the microphone directly: webviews have no mic access, and VS Code's speech API is only
// for speech *providers*. What extensions can do is run VS Code's own dictation ("Voice: Start Dictation in
// Editor"), which types what you say into a text editor. So the mic button opens a small "Speak here" editor
// beside your code, starts dictation in it, and mirrors the words back into the panel:
//
// - Talk mode: what you say appears in the message box live; click the mic again to send it.
// - Think aloud: every pause of a few seconds sends what you said so far to your notes, while you keep talking.
//
// Dictation needs the free "VS Code Speech" extension (it runs on your computer); Talk mode offers to install it.
// You can always type in the "Speak here" editor too.
import * as vscode from 'vscode';

const DICTATION = 'workbench.action.editorDictation.start';
const THINK_FLUSH_MS = 4000;

export type VoiceMode = 'say' | 'think';

export class Voice implements vscode.Disposable {
  private doc: vscode.TextDocument | undefined;
  private subs: vscode.Disposable[] = [];
  private mode: VoiceMode = 'say';
  private sent = 0;            // think aloud: how much of the text has already gone to the notes
  private idle: NodeJS.Timeout | undefined;
  private heard = false;

  constructor(
    private readonly storage: vscode.Uri,
    private readonly post: (msg: object) => void,
  ) {}

  get listening(): boolean { return this.doc !== undefined; }

  async start(mode: VoiceMode): Promise<void> {
    if (this.listening) await this.stop(true);
    this.mode = mode;
    this.sent = 0;
    this.heard = false;
    await vscode.workspace.fs.createDirectory(this.storage);
    // Plain text, not Markdown: some VS Code builds open a Markdown preview beside a .md file.
    const uri = vscode.Uri.joinPath(this.storage, 'Speak here.txt');
    await vscode.workspace.fs.writeFile(uri, new Uint8Array());
    const doc = await vscode.workspace.openTextDocument(uri);
    this.doc = doc;
    await this.clear();
    const editor = await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.Beside, preview: false });
    const end = doc.positionAt(doc.getText().length);
    editor.selection = new vscode.Selection(end, end);

    this.subs.push(
      vscode.workspace.onDidChangeTextDocument((e) => {
        if (e.document !== this.doc) return;
        const text = e.document.getText();
        if (text.trim()) this.heard = true;
        if (this.mode === 'say') this.post({ type: 'voiceText', text: text.trim() });
        else this.scheduleThinkFlush();
      }),
      // Closing the "Speak here" tab is another way to finish.
      vscode.window.tabGroups.onDidChangeTabs((e) => {
        if (this.doc && e.closed.some((t) => t.input instanceof vscode.TabInputText && t.input.uri.toString() === this.doc?.uri.toString())) {
          void this.stop(true, false);
        }
      }),
    );
    this.post({ type: 'voice', state: 'listening', mode });
    try {
      await vscode.commands.executeCommand(DICTATION);
    } catch (e: any) {
      this.post({ type: 'voice', state: 'unavailable', text: String(e?.message ?? e) });
    }
    // If nothing arrives, say how to turn dictation on, without stopping: typing in the editor still works.
    setTimeout(() => { if (this.listening && !this.heard) this.post({ type: 'voice', state: 'silent' }); }, 8000);
  }

  /** Go back to listening after a click in the panel took focus away (dictation belongs to the focused editor). */
  async refocus(): Promise<void> {
    const doc = this.doc;
    if (!doc) return;
    const editor = await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.Beside, preview: false });
    const end = doc.positionAt(doc.getText().length);
    editor.selection = new vscode.Selection(end, end);
    try { await vscode.commands.executeCommand(DICTATION); } catch { /* typing still works */ }
  }

  /** Stop listening. With send=true, what was said goes to the interviewer (talk) or the notes (think aloud).
   *  With 'keep' (used on pause), talk-mode words stay in the message box unsent; notes are still saved. */
  async stop(send: boolean | 'keep', closeTab = true): Promise<void> {
    const doc = this.doc;
    if (!doc) return;
    if (this.idle) clearTimeout(this.idle);
    this.subs.forEach((s) => s.dispose());
    this.subs = [];
    const text = doc.getText();
    const rest = (this.mode === 'think' ? text.slice(this.sent) : text).trim();
    this.doc = undefined;
    if (closeTab) {
      // Closing the editor also ends dictation, which belongs to that editor. (Running the dictation command
      // again would toggle it, but if focus already ended it, that would start listening again.)
      await this.clear(doc);
      await doc.save();
      for (const group of vscode.window.tabGroups.all) {
        for (const tab of group.tabs) {
          if (tab.input instanceof vscode.TabInputText && tab.input.uri.toString() === doc.uri.toString()) {
            await vscode.window.tabGroups.close(tab, true);
          }
        }
      }
    }
    this.post({ type: 'voice', state: 'idle' });
    if (!send || !rest) return;
    if (send === 'keep' && this.mode === 'say') this.post({ type: 'voiceText', text: rest });
    else this.post({ type: 'voiceDone', mode: this.mode, text: rest });
  }

  private scheduleThinkFlush() {
    if (this.idle) clearTimeout(this.idle);
    this.idle = setTimeout(() => {
      if (!this.doc) return;
      const text = this.doc.getText();
      const chunk = text.slice(this.sent).trim();
      if (!chunk) return;
      this.sent = text.length;
      this.post({ type: 'voiceDone', mode: 'think', text: chunk, live: true });
    }, THINK_FLUSH_MS);
  }

  private async clear(doc = this.doc) {
    if (!doc || doc.getText() === '') return;
    const edit = new vscode.WorkspaceEdit();
    edit.delete(doc.uri, new vscode.Range(doc.positionAt(0), doc.positionAt(doc.getText().length)));
    await vscode.workspace.applyEdit(edit);
  }

  dispose() {
    void this.stop(false);
  }
}
