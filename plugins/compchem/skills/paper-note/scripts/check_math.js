#!/usr/bin/env node
// Check that the math in Markdown files renders the way VS Code's Markdown preview shows it.
//
// It renders each file with markdown-it plus VS Code's own built-in KaTeX plugin (the markdown-math extension),
// then reports:
//   - KaTeX errors (formulas that render as red error text),
//   - math-like text left outside $...$: LaTeX commands (\alpha), stray $, subscripts _{...} and superscripts ^ in prose.
// It does NOT catch simple subscripts written as text (r_ij, L_max) or a `|` inside math in a table (it splits the
// cell; use \lvert ... \rvert or \vert). Read for those, or use --html.
//
// Usage:
//   node check_math.js notes/*.md
//   node check_math.js --html notes/mace.md   # rendered HTML, each formula as [math_inline: tex]
// Exit code 1 if any file has issues, 2 if a dependency is missing.
//
// Requirements: Node.js 16+, markdown-it, and VS Code's built-in markdown-math extension on the same machine.
// One-time setup for markdown-it:
//   npm install --prefix ~/.cache/mdcheck markdown-it
// The KaTeX plugin is taken from VS Code: ~/.vscode-server (VS Code Remote-SSH) or a local Linux VS Code install;
// on macOS or Windows, or if it is not found, set MDCHECK_MARKDOWN_MATH=/path/to/extensions/markdown-math
// (the folder inside the VS Code application that contains dist/extension.js).
const fs = require('fs');
const path = require('path');
const Module = require('module');
const HOME = require('os').homedir();  // HOME is unset on Windows; os.homedir() works everywhere

function requireMarkdownIt() {
  try { return require('markdown-it'); } catch (e) {}
  const p = path.join(HOME, '.cache/mdcheck/node_modules/markdown-it');
  if (fs.existsSync(p)) return require(p);
  console.error('markdown-it not found. Run: npm install --prefix ~/.cache/mdcheck markdown-it');
  process.exit(2);
}

function findMarkdownMath() {
  const cands = [];
  if (process.env.MDCHECK_MARKDOWN_MATH) cands.push(process.env.MDCHECK_MARKDOWN_MATH);
  const srv = path.join(HOME, '.vscode-server/cli/servers');
  if (fs.existsSync(srv)) for (const d of fs.readdirSync(srv)) cands.push(path.join(srv, d, 'server/extensions/markdown-math'));
  cands.push('/usr/share/code/resources/app/extensions/markdown-math',
             '/opt/visual-studio-code/resources/app/extensions/markdown-math',
             '/usr/lib/code/extensions/markdown-math');
  const found = cands.map(c => path.join(c, 'dist/extension.js')).filter(fs.existsSync)
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs);
  if (!found.length) { console.error('VS Code markdown-math extension not found; set MDCHECK_MARKDOWN_MATH.'); process.exit(2); }
  return found[0];
}

// The extension expects the 'vscode' module; give it a stub with math enabled.
const vscodeStub = {
  workspace: {
    getConfiguration: () => ({ get: (k, d) => (k === 'enabled' || k === 'math.enabled' ? true : d === undefined ? {} : d) }),
    onDidChangeConfiguration: () => ({ dispose() {} }),
  },
  commands: { executeCommand: () => Promise.resolve() },
};
const origLoad = Module._load;
Module._load = function (req, ...rest) { return req === 'vscode' ? vscodeStub : origLoad.call(this, req, ...rest); };

const markdownit = requireMarkdownIt();
const api = require(findMarkdownMath()).activate({ subscriptions: [] });
const md = markdownit({ html: true });
api.extendMarkdownIt(md);

const strip = s => s.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'");
const args = process.argv.slice(2);
const dumpHtml = args.includes('--html');
let total = 0;
for (const f of args.filter(a => a !== '--html')) {
  const src = fs.readFileSync(f, 'utf8');
  if (dumpHtml) {
    const md2 = markdownit({ html: true }); api.extendMarkdownIt(md2);
    for (const k of Object.keys(md2.renderer.rules)) if (k.startsWith('math')) md2.renderer.rules[k] = (t, i) => `[${k}: ${t[i].content}]`;
    console.log(md2.render(src));
    continue;
  }
  const html = md.render(src);
  const nMath = (html.match(/class="katex"/g) || []).length;
  const problems = [];
  for (const m of html.matchAll(/<span class="katex-error"[^>]*title="([^"]*)"[^>]*>([^<]*)<\/span>/g))
    problems.push(`KATEX ERROR: ${strip(m[1])}  ::  ${strip(m[2])}`);
  // Plain text outside math and code, from the parsed tokens, one line per paragraph / list item / table cell.
  const parts = [];
  for (const t of md.parse(src, {})) {
    if (t.type !== 'inline') continue;
    const txt = (t.children || []).map(c => (c.type === 'text' ? c.content : c.type === 'softbreak' ? ' ' : c.type.startsWith('math') ? ' ⟨math⟩ ' : '')).join('');
    parts.push(`[L${t.map ? t.map[0] + 1 : '?'}] ` + txt);
  }
  const pats = [
    [/\\[a-zA-Z]+/g, 'backslash command outside math'],
    [/\$/g, 'literal $ outside math (unmatched or broken delimiter)'],
    [/[A-Za-z\)]_\{[^}]*\}/g, 'subscript _{...} outside math'],
    [/[A-Za-z\)\]]\^[\{\(0-9A-Za-z-]/g, 'superscript ^ outside math'],
  ];
  for (const [re, what] of pats)
    parts.forEach(l => { const hits = l.match(re); if (hits) problems.push(`${what}: ${[...new Set(hits)].join(' ')}  ::  ${l.trim().slice(0, 160)}`); });
  total += problems.length;
  console.log(`== ${f}: ${nMath} math spans rendered, ${problems.length} issue(s)`);
  for (const p of problems) console.log('  - ' + p);
}
process.exitCode = total ? 1 : 0;
