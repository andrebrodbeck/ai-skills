---
name: paper-note
description: Write a dense, checkable reference note (Markdown with KaTeX math) about a research paper from its PDF, so Claude can later use the paper without rereading it, and keep the notes in a project's papers index. A subagent reads the rendered PDF pages and writes the note in a fixed format; the main session checks key equations and numbers against the PDF before the note counts as checked. Use this whenever the user wants to summarize a paper for a project, make or update notes on papers, build a literature index for Claude, or check an existing paper note against its PDF, even if they just say "read this paper and remember the important parts".
---

# Paper notes

Goal: one note per paper with exact equations, settings and numbers, page and table pointers, and an honest list of
what the paper doesn't say, so later sessions read a 1-page note instead of a 20-page PDF. Reading whole papers in
every session is slow and costly; a wrong number in a note is worse than no note, hence the check step.

**Last checked** on 2026-12-18 with Claude Code 2.1.352. The skill relies on the Read tool reading PDF pages as
images (at most 20 pages per call; page ranges need `pdftoppm` from poppler), on subagents with a cheaper model, and
on `${CLAUDE_SKILL_DIR}`; these can change. On Bedrock, Vertex or Foundry, or with telemetry off, the Read tool reads
only the first 10 pages of a long PDF (since 2.1.347); then render the needed pages with `pdftoppm -png -r 150 -f
<first> -l <last> pdf/<key>.pdf <scratch>/<key>` and read the PNG files. Before the first note in a project, tell the
user the date and ask whether to check these facts first; continue only after the answer. If yes, ask Claude Code's
built-in docs agent (subagent type `claude-code-guide`) to confirm them; if that agent isn't available, start from
the docs index `https://code.claude.com/docs/llms.txt` and find the pages on skills, subagents and the Read tool
there. Report differences, follow the docs, and offer to update the skill in the group repo (skill
`contribute-skill`).

**Ask before reading** the user's files for suggestions (steps below): list the files and commands you plan to read
or run, ask the user to approve the list (they can strike items), and read only what was approved.

## When to use

- A new paper matters for the project and Claude should know its method, settings and results later.
- An existing note needs checking against the PDF, or turned out to be wrong.
- Setting up a literature index for a project.

## Files in the project

**Existing setup first.** This skill often runs where Claude has already worked. Look first: an existing papers
folder, notes folder or `.bib` file in the project (`find <project_dir> -maxdepth 3 -iname '*paper*' -o -iname
'*.bib' -o -iname '*literature*'`), folders named in CLAUDE.md or README, and notes that already exist there. If
there is a structure, use it: its folder, index, key convention (e.g. the `.bib` cite keys) and note format, and fit
the steps below to it; propose changes to it only when the user asks. Ask when it's unclear. Only if there is none,
suggest this layout in `<project_dir>/docs/papers/`:

- `INDEX.md`: one table row per paper (key, title with authors, venue and DOI/arXiv id, why it matters, PDF, note,
  status `todo` / `draft` / `checked`). Later sessions read this first.
- `pdf/<key>.pdf` (and `pdf/<key>-si.pdf` for the supplement). Add `pdf/` to `.gitignore`: publishers' PDFs don't
  belong in a repo.
- `notes/<key>.md`: the notes, tracked in git.

Key: the method or dataset name in lowercase if there is a well-known one (`mace`, `qm9`), else
`<firstauthor><year>` (`smith2023`, then `smith2023a`). No version or date in the key.

If the project has a CLAUDE.md, offer to add two lines: "Paper notes: read `docs/papers/INDEX.md` first, then the
note; open a PDF only for a section the note points to. Check a `draft` note's numbers against the PDF before
relying on them."

## How to do it

1. **Add the paper.** The user provides the PDF (don't download papers on your own). Copy it to `pdf/<key>.pdf`, add
   the `INDEX.md` row with status `todo`.
2. **Project context and conventions, once per project.** Draft 3 to 6 sentences on what the project does and which
   questions the papers should answer from the project's CLAUDE.md, README and plan or TODO files (ask the user to
   point to them if there are none), and let the user correct the draft. Ask once how units should be written in
   the notes, with the trade-offs:
   - Unicode text (default): `eV/Å²`, `kcal mol⁻¹`; readable raw and rendered, compact;
   - LaTeX in math: `$\text{eV}/\text{Å}^2$`; renders well, noisy as raw text, more tokens;
   - plain ASCII: `eV/A^2`, `kcal/mol`; easiest to grep, but `Å` and `A` can't be told apart.
   Keep context and units choice at the top of `INDEX.md` so every note uses the same. For this paper, propose a
   focus from the project's open questions (e.g. "the loss and its weights", "dataset sizes and splits") and let the
   user confirm it.
3. **Write the note with a subagent**, one per paper (several papers run in parallel). A cheaper model such as
   Sonnet is enough. Its brief: the prompt in `${CLAUDE_SKILL_DIR}/note_prompt.md` (everything after "Prompt (copy
   from here)") with `{KEY}`, `{TITLE}`, `{FOCUS}`, `{PROJECT_CONTEXT}`, `{UNITS}` filled in, plus:
   - read the PDF as **rendered page images** with the Read tool (`pages`, at most 20 per call), not only as
     extracted text: text extraction scrambles equations and tables;
   - write the note to a scratch file and report its path; the main session moves it to `notes/<key>.md`.
   The main session doesn't read the whole PDF itself.
4. **Check it** in the main session; only this makes the status `checked`:
   - compare the one to three key equations with the page images, symbol by symbol (signs, exponents, weights,
     indices, normalization);
   - compare three to five numbers (setup table, main results) with the PDF;
   - for each "not stated" that matters: `pdftotext -nopgbrk pdf/<key>.pdf <scratch>/<key>.txt` (poppler), then
     `grep -n -i` for the term (learning rate, batch size, epochs, split, level of theory);
   - check that the "Where to look" pointers exist; remove anything the paper doesn't say; inferences must carry
     "(inference)".
5. **Math check** (optional, needs Node.js): `node ${CLAUDE_SKILL_DIR}/scripts/check_math.js notes/<key>.md` renders
   the note with VS Code's own KaTeX plugin and lists formulas that fail and math left outside `$...$`. Setup and
   limits are in the script header. Without Node, read the note in the Markdown preview.
6. **File it.** Set the status in the note's front matter and in `INDEX.md`, saying who checked what, e.g.
   `checked (2026-01-15: subagent draft, main session checked Eqs. 3, 7 and Table 2 against the PDF)`. Commit the
   note and `INDEX.md`, never the PDF.

## Correcting a note

- Small fix: mark the old text `[OUTDATED YYYY-MM-DD: reason]` in place and write the correction after it, so readers
  see that a fact changed.
- Full rewrite: keep the format and add `## Changes (YYYY-MM-DD)` at the end with what changed and why.
- If the wrong fact was used elsewhere (plans, code comments, a manuscript), tell the user where.

## Rules

- Notes contain only what the paper says. Gaps are written as `not stated`, never filled from memory.
- Don't put unpublished results or manuscript text into notes in a public repo.
- A `draft` note's equations and numbers are checked against the PDF before they go into a decision, a plan or a
  manuscript.

## Example

`INDEX.md` row:

```
| mace | MACE: higher order equivariant message passing (Batatia et al., NeurIPS 2022, arXiv:2206.07697) | Baseline MLIP architecture | `pdf/mace.pdf` | `notes/mace.md` | draft |
```
