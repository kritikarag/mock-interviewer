// Turns an interviewer message into what should be read aloud. Code blocks are not read (a voice reading
// `for (let i = 0; ...` helps nobody); it says where to look instead. Markdown marks are dropped so the
// voice doesn't say "asterisk". This function is also injected into the panel's script as source text,
// so it must stay self-contained (no imports, no helpers outside it).
export function speakable(text: string): string {
  let t = String(text ?? '');
  t = t.replace(/```[\s\S]*?(```|$)/g, ' (see the code in the panel) ');
  t = t.replace(/`([^`\n]{1,40})`/g, '$1');                     // short inline code: read the name
  t = t.replace(/`[^`\n]*`/g, ' (see the code in the panel) ');    // long inline code: don't
  t = t.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1');                 // links and images: keep the words
  t = t.replace(/https?:\/\/\S+/g, 'the link in the panel');
  t = t.replace(/^\s{0,3}#{1,6}\s+/gm, '');                        // headings
  t = t.replace(/^\s*[-*+]\s+/gm, '');                             // bullet marks
  t = t.replace(/(\*\*|\*)(\S[^*]*?\S|\S)\1/g, '$2');                // *bold* and *italics*
  t = t.replace(/(^|[^\w])(__|_)(\S[^_]*?\S|\S)\2(?!\w)/g, '$1$3');  // _italics_, but not snake_case names
  t = t.replace(/(\w)_(?=\w)/g, '$1 ');                             // total_pages -> "total pages"
  t = t.replace(/([^\s.!?:;,()])[ \t]*\n\s*/g, '$1. ').replace(/\s*\n\s*/g, ' ');  // a line end is a pause
  t = t.replace(/(\(see the code in the panel\)[.\s]*){2,}/g, '(see the code in the panel) ');
  return t.replace(/\s+/g, ' ').replace(/^[.\s]+/, '').trim();
}
