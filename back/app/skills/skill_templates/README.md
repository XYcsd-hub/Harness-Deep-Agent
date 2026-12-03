# 技能模板目录

本目录用于存放可复用的客服技能模板。`SkillLoader` 会同时扫描
`app/skills/builtin/*/SKILL.md` 与本目录下的 `*/SKILL.md`（内置技能优先）。

## 目录约定

```
app/skills/skill_templates/
└── your_skill_name/
    └── SKILL.md
```

## SKILL.md 格式

文件必须以 YAML front matter 开头，包含 `name`、`description`、`keywords`：

```markdown
---
name: your_skill_name
description: 一句话说明这个技能解决什么问题
keywords: [关键词1, 关键词2, 关键词3]
---

# 技能标题

## 适用场景
...

## 前置信息
...

## 执行流程
1. 调用 `tool_name(param=...)`
2. ...

## 异常与升级
...

## 输出模板
```
...
```
```

## 编写要求

1. `name` 使用小写英文 + 下划线，全局唯一；目录名与 `name` 保持一致。
2. `description` 用中文说明业务价值，避免出现英文冒号（便于无 PyYAML 时解析）。
3. `keywords` 使用行内数组 `[a, b, c]`，覆盖客户常见中文说法。
4. 正文写“可执行流程”：每一步明确工具名、参数、判断条件与输出。
5. 写操作必须注明“仅在客户明确要求时执行”，并说明权限与风险。
6. 结尾提供中文输出模板，便于主控 Agent 直接复用。
