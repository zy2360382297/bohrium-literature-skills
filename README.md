# Bohrium Campus Challenge 2026 Literature Skills

Public submission bundle for the 10 literature-reading and academic-writing
skills created for the Bohrium Campus Challenge, Zhengzhou University station,
Period 1.

Each directory under `skills/` is an independent Codex/Claude-style Skill with
valid `SKILL.md` metadata and shared page-evidence tooling. The scripts use the
actual supplied scientific inputs and never include prepared formal answers.

## Skills

| Challenge | Skill directory |
|---|---|
| 阅读01｜文献文档解析 | [`skills/pdf-evidence-parser`](skills/pdf-evidence-parser/) |
| 阅读03｜文献翻译 | [`skills/evidence-preserving-translator`](skills/evidence-preserving-translator/) |
| 阅读10｜文献总结与结构化笔记 | [`skills/structured-paper-notes`](skills/structured-paper-notes/) |
| 阅读14｜Nanopublication | [`skills/evidence-bound-nanopublications`](skills/evidence-bound-nanopublications/) |
| 阅读15｜文献知识图谱构建 | [`skills/literature-knowledge-graph`](skills/literature-knowledge-graph/) |
| 写作02｜学术语言润色 | [`skills/academic-language-polisher`](skills/academic-language-polisher/) |
| 写作04｜参考文献与引用管理 | [`skills/citation-reference-manager`](skills/citation-reference-manager/) |
| 写作08｜引言与相关工作写作 | [`skills/related-work-writer`](skills/related-work-writer/) |
| 写作09｜方法与实验章节写作 | [`skills/methods-reproducibility-writer`](skills/methods-reproducibility-writer/) |
| 写作13｜LaTeX 写作与编译 | [`skills/latex-paper-builder`](skills/latex-paper-builder/) |

## Evidence workflow

The shared extractor reads `/input/case.json` and `/input/task.md`, discovers
the actual input files, and creates page/block evidence, reading order, sections,
tables, figure regions, formula candidates, and previews. Semantic work is
performed by the task-specific Skill from that evidence. Unreadable or missing
content is reported as `partial` or `unable`, never filled by assumption.

Dependencies, result fields, error handling, and minimal examples are documented
inside each `SKILL.md` and its `references/evidence-contract.md`.

## Quality upgrades in this revision

- The shared finalizer preserves every `output_contract` key and writes a
  contract-safe baseline before optional extraction.
- PDF evidence keeps page, paragraph/block, quote, reading-order, table,
  formula, and preview records; missing capabilities are reported rather than
  fabricated.
- Translation output tracks glossary terms, protected numbers/citations, and
  source-to-target paragraph alignment.
- Structured notes require section anchors, paper-card fields, and explicit
  unresolved items.
- Nanopublications use atomic assertions plus quote and locator audits, deterministic TriG/N-Quads reification, JSON-LD, exact character spans, and block hashes.
- Knowledge graphs isolate entities by source paper, reject unproven
  cross-paper aliases, retain conflicts, expose finding/value/table-row nodes,
  execute answered/empty/unable queries, and render an SVG preview.
- Citation management performs conservative DOI/title-first-author-year
  deduplication, citation-key synchronization, first-appearance numeric
  renumbering, BibTeX/RIS/CSL-JSON export, and final manuscript-bibliography
  audits.
- Methods extraction covers workflow, experimental setup, data/splits,
  baselines/metrics, environment/reproducibility, and limitations/validation,
  with verbatim locators and conflict reporting.
- LaTeX builds record compiler diagnostics, clean-rebuild hashes, and real
  rendered previews for the first page and up to eight pages when a renderer is
  available.
- New prose parameter extraction preserves source quotes and distinguishes
  reported-only values from labels inferred from explicit experimental text.
- Citation claim checks keep metadata matching separate from semantic support;
  local-only matches are honestly classified as `unverified`.
- Related-work audits now report paragraph-level citation coverage and
  pairwise comparison language.
- Nanopublication output includes deterministic TriG and N-Quads serialization;
  syntax is machine-checked, while scientific entailment and canonical identity
  remain explicitly review-required.
- The current regression suite passes 59 tests, including end-to-end contract,
  citation, methods, graph nodes/queries, LaTeX rebuild hashes, translation-token,
  and unsourced-claim checks. These are engineering tests, not formal-case scores.
- On 2026-12-10, all ten packages passed the official Playground CLI dry-run,
  and the native JSONL agent trace passed `playground trace validate`.

## Runtime dependencies

Python 3.10+ is required. PyMuPDF 1.23+ is preferred; pypdf 3+ and Poppler
`pdftotext` are fallbacks. Tesseract is optional and used only for pages without
a usable text layer. LaTeX tools are task-specific and declared by the evaluation
runtime. The Skills report missing capabilities instead of installing packages or
inventing outputs.
