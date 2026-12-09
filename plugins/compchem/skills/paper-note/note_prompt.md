# Prompt for one paper note

Used by the `paper-note` skill as the brief for the subagent that writes the note (or pasted into any chat model,
one fresh chat per paper). Fill in `{KEY}`, `{TITLE}`, `{FOCUS}`, `{PROJECT_CONTEXT}` and `{UNITS}`. Default for
`{UNITS}`: "as text with Unicode: eV/Å², kcal mol⁻¹" (alternatives: "in math with \text{}: $\text{eV}/\text{Å}^2$",
or "plain ASCII: eV/A^2, kcal/mol").

Why this format: the note is read later by a model with a limited budget instead of the whole paper. It must be
dense, exact where it matters (equations, numbers, settings), honest about what is missing, and say where in the
paper to look for more. Every note is `draft` until its key equations and numbers are checked against the PDF.

---

## Prompt (copy from here)

You are writing a reference note about one research paper for a research project. The note will be read by a coding
assistant that cannot afford to read the whole paper, so accuracy and density matter more than readability.

**Project context.** {PROJECT_CONTEXT}

**This paper:** {TITLE}  (key: {KEY})
**What to focus on:** {FOCUS}

**Rules.**
1. Use only what the paper states. Never fill gaps from your own knowledge. If something is not in the paper, write
   `not stated`.
2. Copy equations, hyperparameters, dataset sizes, split sizes and result numbers exactly. Write equations in LaTeX
   and define every symbol. Do not round or paraphrase numbers. Give units.
   Math formatting (the note is read in a Markdown preview that renders KaTeX, e.g. VS Code or GitHub):
   - Every symbol goes in math, also in prose, lists and tables: `$r_{ij}$`, `$L_{\max}$`, `$\lambda_1$`, `$O(N^2)$`,
     never plain `r_ij`, `L_max`, `lambda_1`. Word subscripts in `\text{}`: `$E^\text{ref}$`.
   - Inline `$...$` with no space after the opening or before the closing `$`, and no letter directly after the
     closing `$` (write `$\Delta\text{ZPE}$`, not `$\Delta$ZPE`). Display math: `$$` on its own line.
   - No `|` inside math in a table row (it splits the cell): use `\lvert x\rvert`, `\lVert x\rVert`, `\vert`.
   - A table needs a blank line before it. Code names in backticks.
   - Units: {UNITS}
3. Put the section, table, figure or equation number next to every important claim, so it can be found again.
4. If the text is garbled (broken equations, scrambled tables), say so and mark the item `[unclear]` instead of
   guessing.
5. No filler, no praise, no restating the abstract. Bullet points and tables, not prose paragraphs. Aim for 600 to
   1200 words, longer only if the focus areas need exact equations or large result tables.
6. Do not ask questions. Produce the note in one reply.

**Output format (exactly these headings, in this order):**

```
---
key: {KEY}
title: <full title>
authors: <first author et al.>
year / venue: <...>
link: <arXiv/DOI if stated, else not stated>
status: draft
---

## One-line role
<what this paper is for in the project, one sentence>

## Core idea
<3 to 6 bullets: problem, approach, main claim>

## Method details
<exact equations in LaTeX with symbol definitions; model and training objective; loss terms and weights; how
 targets or labels are generated. Cite equation/section numbers.>

## Setup and hyperparameters
<data (names, sizes, splits, label source, level of theory or measurement), model sizes, optimizer, learning rate,
 batch size, epochs, hardware, anything needed to reproduce. Table preferred.>

## Evaluation
<metrics with exact definitions; baselines compared; main results as a table with exact numbers and table numbers>

## Code and data
<repo URLs, checkpoints, dataset links, license notes, if stated>

## Limitations, pitfalls, caveats
<what the authors admit, plus anything that would confound a comparison (units, conventions, label source,
 preprocessing)>

## Relevance to the project
<specific: which project questions this informs and how. Only claims supported by the paper; mark any inference
 with "(inference)".>

## Where to look in the paper
<list of "topic -> section/page/table" pointers for details this note leaves out>

## Uncertain or missing
<everything marked [unclear] or not stated that matters for the focus areas>
```
