---
name: shell-priority 
description: 在 Windows 上执行命令时自动触发。定义 shell 执行优先级：pwsh > powershell > cmd > git bash。所有 Windows 命令执行都应使用此优先级。
---

## When to use me

**自动触发条件**：在 Windows 上执行任何命令

## Shell Priority (highest to lowest)

1. **pwsh** - 首选（PowerShell Core 7+）
2. **powershell** - 备选（Windows PowerShell 5.1）
3. **cmd** - 仅用于 CMD 特有命令
4. **git bash** - 仅用于 Git 操作

## 执行方式

```powershell
# 用 pwsh 执行
pwsh -Command "Remove-Item 'path\to\file'"

# 或用 powershell
powershell -Command "Remove-Item 'path\to\file'"
```

## 注意事项

- 优先使用 PowerShell 的 Cmdlet（如 `Remove-Item` 替代 `del`）
- 所有 Windows bash 命令必须用 `pwsh -Command` 或 `powershell -Command` 包装
