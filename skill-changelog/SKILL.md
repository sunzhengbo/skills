---
name: skill-changelog
description: 维护和更新任意 Skill 的版本变更说明文件（CHANGELOG.md）。当修改、新增、重构或修复任何 Skill（包括其 SKILL.md、references/、scripts/ 或 assets/）时自动触发，确保在对应 Skill 根目录下创建或更新独立的 CHANGELOG.md，并在 SKILL.md 中保留关联引用。
---

# Skill 版本变更说明维护规范 (Skill Changelog)

当对任意 Skill（位于全局 `~/.agents/skills/<skill-name>/` 或工作区 `.agents/skills/<skill-name>/`）进行创建、修改、规则调整或脚本更新时，必须同步执行本规范，维护该 Skill 根目录下的独立 `CHANGELOG.md` 文件。

---

## 一、 CHANGELOG.md 格式要求

1. **文件位置**：被修改 Skill 的根目录下，文件名为 `CHANGELOG.md`（与 `SKILL.md` 同级）。
2. **标题层级与排版规则**：
   - **一级标题（H1）**：固定为 `# 版本变更说明`（不使用版本号）。
   - **二级标题（H2）**：仅使用日期 `## YYYY-MM-DD`，按日期倒序排列（最新日期在最上方）。
   - **变更条目**：在对应日期 H2 下使用无序列表（`- `）逐条说明本次修改的具体内容（如新增功能、规则调整、脚本参数或排版变更）。
   - **同日多次修改**：若同一天内对该 Skill 进行了多次修改，将新增变更项合并追加到当日的 `## YYYY-MM-DD` 列表下，不重复创建相同日期的 H2 标题。

### 标准模板

```markdown
# 版本变更说明

> **维护规则**：每次修改本 Skill（包括 `SKILL.md`、`references/` 规范文档或 `scripts/` 脚本）时，必须在本文件顶部新增或更新当日 `## YYYY-MM-DD` 二级标题（H2），并使用无序列表记录具体变更内容。

## 2026-11-19

- 具体变更内容说明 1。
- 具体变更内容说明 2。
```

---

## 二、 操作步骤

每次完成对目标 Skill 的修改后，按以下两步收尾：

### 步骤 1：创建或更新 `<skill-dir>/CHANGELOG.md`
- **若 `CHANGELOG.md` 已存在**：
  - 检查顶部是否已有当日日期 `## YYYY-MM-DD`；
  - 若已有当日 H2，在当日无序列表中追加本次修改条目；
  - 若无当日 H2，在 `# 版本变更说明`（及维护规则提示块）下方插入新的 `## YYYY-MM-DD` 章节并列出变更项。
- **若 `CHANGELOG.md` 不存在**：
  - 按上方标准模板创建 `<skill-dir>/CHANGELOG.md`；
  - 若能通过文件修改时间或 Git 历史确认此前的关键演进节点，可一并补录历史日期节点；否则从当日日期开始记录。

### 步骤 2：在 `<skill-dir>/SKILL.md` 末尾建立关联引用
检查目标 Skill 的 `SKILL.md` 末尾是否已包含指向 `CHANGELOG.md` 的维护说明。若尚未包含，在 `SKILL.md` 末尾追加以下精简段落（保持 `SKILL.md` 简洁，不在 `SKILL.md` 内重复堆放变更列表）：

```markdown
---

## 技能维护与版本变更记录

每次修改本技能（包括 `SKILL.md`、`references/` 规范文档或 `scripts/` 脚本）时，必须同步更新同目录下的 [CHANGELOG.md](CHANGELOG.md)（以 `# 版本变更说明` 为 H1、日期 `## YYYY-MM-DD` 为 H2、无序列表记录变更项）。
```
