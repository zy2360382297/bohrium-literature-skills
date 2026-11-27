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
