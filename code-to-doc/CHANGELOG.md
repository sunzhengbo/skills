# 版本变更说明

> **维护规则**：每次修改本 Skill（包括 `SKILL.md`、`references/` 规范文档或 `scripts/` 脚本）时，必须在本文件顶部新增或更新当日 `## YYYY-MM-DD` 二级标题（H2），并使用无序列表记录具体变更内容。

## 2026-12-17

- 统一 `SKILL.md` 截图命名示例为 `fig-1-1-login.png`、`fig-2-1-site-create.png`，与 `references/screenshot-guide.md` 保持一致。
- 明确单文件 `.html` 输出需将截图以 Base64 Data URI 内嵌，确保离线/单文件分发时图片可用。

## 2026-12-10

- 初始创建 `code-to-doc` 技能：定义从项目源码逆向提取操作流程并生成面向终端用户的分章节、分步骤、带截图说明文档的五阶段工作流。
- 新增 `references/doc-structure-template.md`：规范用户使用文档章节骨架、单功能步骤模板、用户视角术语替换表、警示框规范及无真实截图时的降级占位模板。
- 新增 `references/screenshot-guide.md`：规范 Web 与桌面应用界面截图采集流程、命名规则、元素编号标注建议及 Word（`.docx`）等比嵌图尺寸换算规则。
