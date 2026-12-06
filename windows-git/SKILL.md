---
name: windows-git
description: Windows 系统专用的 Git 操作技能。使用 pwsh/PowerShell 优先，避免 Linux 命令（如 export），使用 Windows 路径格式。当需要在 Windows 上执行 Git 操作时自动触发。
---

## When to use me

**自动触发条件**：在 Windows 系统上执行任何 Git 相关命令或操作

## Shell Priority (highest to lowest)

1. **pwsh** - 首选（PowerShell Core 7+）
2. **powershell** - 备选（Windows PowerShell 5.1）
3. **cmd** - 仅用于 CMD 特有命令
4. **git bash** - 最后选择（仅当其他 shell 不适用时）

## Windows Git Commands

### 设置环境变量（使用 PowerShell 语法）

```powershell
# ❌ 错误：Linux export 语法
export GIT_EDITOR="code --wait"

# ✅ 正确：PowerShell 语法
$env:GIT_EDITOR="code --wait"

# 设置多个环境变量
$env:GIT_EDITOR="code --wait"
$env:GIT_PAGER="code"
$env:GIT_TRACE="1"
```

### Git 配置命令

```powershell
# 全局配置
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"

# 设置编辑器（使用 PowerShell 路径）
git config --global core.editor "code --wait"

# 设置行尾符（Windows 推荐）
git config --global core.autocrlf true
```

### 路径处理

```powershell
# ✅ 使用正斜杠或转义反斜杠
git config --global core.editor "code --wait"
git config --global core.editor "notepad"

# 在 PowerShell 中使用 Git 路径
$repoPath = "C:\Users\tiffin\project"
Set-Location $repoPath

# 或使用正斜杠（Git 兼容）
$repoPath = "C:/Users/tiffin/project"
Set-Location $repoPath
```

### 常用 Git 操作（PowerShell 环境）

```powershell
# 克隆仓库
git clone https://github.com/user/repo.git "C:\Projects\repo"

# 查看状态
git status

# 分支操作
git branch -a                    # 查看所有分支
git checkout -b feature-branch   # 创建并切换分支
git merge main                   # 合并分支

# 提交操作
git add .                        # 添加所有文件
git add "path\to\file.txt"       # 添加特定文件（使用反斜杠）
git commit -m "Commit message"

# 远程操作
git remote -v
git push origin main
git pull origin main
```

### PowerShell 脚本中的 Git 操作

```powershell
# 示例：自动化 Git 工作流
function Invoke-GitWorkflow {
    param(
        [string]$CommitMessage,
        [string]$BranchName = "main"
    )
    
    # 检查 Git 是否可用
    if (!(Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Error "Git is not installed or not in PATH"
        return
    }
    
    # 执行 Git 操作
    git add .
    git commit -m $CommitMessage
    git push origin $BranchName
    
    Write-Host "Git workflow completed successfully" -ForegroundColor Green
}

# 使用示例
# Invoke-GitWorkflow -CommitMessage "Update feature"
```

### 环境变量设置（会话级）

```powershell
# 临时设置环境变量（当前会话有效）
$env:GIT_SSL_NO_VERIFY="true"
$env:GIT_CURL_VERBOSE="1"

# 永久设置环境变量（用户级别）
[Environment]::SetEnvironmentVariable(
    "GIT_EDITOR", 
    "code --wait", 
    "User"
)

# 永久设置环境变量（系统级别，需要管理员权限）
[Environment]::SetEnvironmentVariable(
    "GIT_EDITOR", 
    "code --wait", 
    "Machine"
)
```

### Git 凭据管理（Windows）

```powershell
# 使用 Git Credential Manager（Windows 默认）
git config --global credential.helper wincred

# 清除保存的凭据
cmdkey /list | ForEach-Object {
    if ($_ -match "target:git:.*") {
        $cred = $_.Split('=')[1]
        cmdkey /delete:$cred
    }
}

# 或使用 PowerShell 凭据管理器
[System.Diagnostics.Process]::StartInfo(
    "cmdkey.exe", 
    "/list"
) | Out-Null
```

### 处理 Windows 路径问题

```powershell
# 在 PowerShell 中安全处理路径
$projectPath = "C:\Users\tiffin\My Project"

# 使用引号包裹路径（处理空格）
git clone "https://github.com/user/repo.git" "$projectPath"

# 使用 Git 的 POSIX 路径支持
$posixPath = $projectPath -replace '\\', '/'
Set-Location $posixPath
```

### Git 别名设置（Windows 友好）

```powershell
# 设置常用别名
git config --global alias.co checkout
git config --global alias.br branch
git config --global alias.ci commit
git config --global alias.st status
git config --global alias.unstage "reset HEAD --"
git config --global alias.last "log -1 HEAD"
git config --global alias.lg "log --oneline --graph --all"

# Windows 特定别名
git config --global alias.fixcrlf "!git config core.autocrlf input"
```

### 常见问题解决

#### 问题 1：Git 命令找不到
```powershell
# 检查 Git 是否安装
Get-Command git -ErrorAction SilentlyContinue

# 如果没有安装，使用 winget 安装
winget install Git.Git

# 或使用 chocolatey
choco install git -y
```

#### 问题 2：行尾符问题
```powershell
# 配置 Git 正确处理行尾符
git config --global core.autocrlf true
git config --global core.safecrlf true

# 转换现有文件的行尾符
git add --renormalize .
```

#### 问题 3：权限问题
```powershell
# 以管理员身份运行 PowerShell 后再执行 Git 命令
# 或使用 runas 命令
Start-Process powershell -Verb RunAs -ArgumentList "git config --system core.editor 'code --wait'"
```

## 注意事项

- **永远不要使用** `export` 命令（Linux 语法）
- **始终使用** `$env:VAR_NAME="value"` 设置环境变量（PowerShell 语法）
- **路径处理**：Git 支持正斜杠和反斜杠，但在 PowerShell 字符串中注意转义
- **Shell 优先级**：pwsh > powershell > cmd > git bash
- **凭据管理**：使用 Windows Credential Manager（wincred）
- **行尾符**：配置 `core.autocrlf = true` 以适应 Windows

## 推荐的 Git for Windows 配置

安装 Git for Windows 后，建议进行以下配置：

```powershell
# 基础配置
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"

# Windows 特定配置
git config --global core.autocrlf true
git config --global core.safecrlf true
git config --global core.editor "code --wait"
git config --global credential.helper wincred

# 性能优化
git config --global core.preloadindex true
git config --global core.fscache true
git config --global gc.auto 256

# 用户体验
git config --global color.ui auto
git config --global help.autocorrect 1
```
