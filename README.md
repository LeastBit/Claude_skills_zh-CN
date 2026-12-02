# Anthropic Skills 简体中文版

这是 [Anthropic Skills](https://github.com/anthropics/skills) 的简体中文学习版本。每个技能目录都包含 `SKILL.md`，并按需提供脚本、参考资料和资源。Claude 可在执行特定任务时加载这些说明。

本轮以 [anthropics/skills@6e83444](https://github.com/anthropics/skills/commit/6e83444ffacecd38b93d1be8381967de84a427f6) 为对照，更新了文档处理、MCP Builder、Skill Creator 和前端设计，并加入 Claude Academy 学习指南和回答复核技能。[Claude API 技能](./skills/claude-api)包含各语言 SDK、模型与版本迁移、Managed Agents 和 OpenTelemetry 等技术参考。

## 技能目录

| 用途 | 技能 |
|---|---|
| 创意与设计 | [algorithmic-art](./skills/algorithmic-art)、[canvas-design](./skills/canvas-design)、[frontend-design](./skills/frontend-design)、[slack-gif-creator](./skills/slack-gif-creator)、[theme-factory](./skills/theme-factory) |
| 开发与构建 | [mcp-builder](./skills/mcp-builder)、[web-artifacts-builder](./skills/web-artifacts-builder)、[webapp-testing](./skills/webapp-testing)、[skill-creator](./skills/skill-creator)、[claude-api](./skills/claude-api) |
| 企业与沟通 | [brand-guidelines](./skills/brand-guidelines)、[doc-coauthoring](./skills/doc-coauthoring)、[internal-comms](./skills/internal-comms) |
| 文档处理 | [docx](./skills/docx)、[pdf](./skills/pdf)、[pptx](./skills/pptx)、[xlsx](./skills/xlsx) |
| 学习与复核 | [academy-guide](./skills/academy-guide)、[discernment-nudge](./skills/discernment-nudge) |

文档技能涵盖 Word 修订与批注、PDF 表单与 OCR、PowerPoint 版式与结构化主题，以及 Excel 公式重算。MCP Builder 提供 TypeScript SDK v2、v1 和 Python 参考。Skill Creator 提供用例评测、基准对比、盲测、查看器及触发描述优化流程。技能命名和元数据参考 [Agent Skills 规范](./spec/agent-skills-spec.md)及[中文模板](./template/SKILL_zh-CN.md)。

## 如何使用

### Claude Code

在 Claude Code 中添加本仓库的 marketplace，再按需安装插件。

```text
/plugin marketplace add LeastBit/Claude_skills_zh-CN
/plugin install document-skills@claude-skills-zh-cn
/plugin install example-skills@claude-skills-zh-cn
/plugin install academy-guide@claude-skills-zh-cn
/plugin install discernment-nudge@claude-skills-zh-cn
/plugin install claude-api@claude-skills-zh-cn
```

安装后可在任务中直接提到技能，例如「用 PDF 技能提取 `申报表.pdf` 的表单字段」。

### Claude.ai 与 Claude API

可从 `skills/` 选取一个完整技能目录，按 [Claude.ai 技能使用说明](https://support.claude.com/en/articles/12512180-using-skills-in-claude)上传自定义技能。通过 Claude API 使用预置或自定义技能时，参见 [Skills API Quickstart](https://docs.claude.com/en/api/skills-guide#creating-a-skill)。

## 许可与来源

本仓库的技能源自 Anthropic，中文文件为本仓库的译文或本地化改编。文档处理四项技能现随上游采用 Apache 2.0。其他技能各自的条款见对应目录中的 `LICENSE.txt`，第三方资料见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。

示例用于演示和学习。Claude 产品内置能力的实现可能与示例不同，在关键任务中使用前请先在自己的环境中测试。

关键词：Claude skills、Claude Skills 中文教程、Anthropic Skills、Agent Skills
