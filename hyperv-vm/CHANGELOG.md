# 版本变更说明

> **维护规则**：每次修改本 Skill（包括 `SKILL.md`、`references/` 规范文档或 `scripts/` 脚本）时，必须在本文件顶部新增或更新当日 `## YYYY-MM-DD` 二级标题（H2），并使用无序列表记录具体变更内容。

## 2026-12-17

- 新增引用文档 [references/network-carrier-loss.md](references/network-carrier-loss.md)：补充 Linux 客体机在宿主机休眠唤醒或重启初期出现 `NO-CARRIER` 掉 IP 的原因说明、恢复方式及静态网卡 `systemd-networkd` `IgnoreCarrierLoss=yes` drop-in 配置方法。
- 更新 `SKILL.md` 静态网卡规范段落，精简引用 `references/network-carrier-loss.md`。
- 将 `Notes` 模板中的 SSH 公钥示例路径替换为通用环境变量占位符 `$env:USERPROFILE\.ssh\id_rsa.pub`。

## 2026-12-16

- 创建 `hyperv-vm` Skill，固化 Hyper-V 虚拟机创建与初始化规范：根目录 `(Get-VMHost).VirtualMachinePath` 与一机一目录结构（`Virtual Machines` / `Snapshots` / `VirtualHardDisks`）、命名规范 `<系统名>_<版本>_<架构>`、安装来宾扩展并验证手动复制粘贴（Windows 增强会话 / Linux `xrdp` 增强会话或 SSH）、完成初始化后创建 `clean os` 检查点。
- 新增虚拟机本体说明（`Notes`）规范：强制要求通过 `Set-VM -Notes` 在虚拟机本体（而非单个检查点）中记录 `[登录与凭证]`（用户名、明文测试密码、SSH 免密、`sudo` 权限）与 `[连接与交互]`（主机名、网络、连接方式、复制粘贴方式）。
- 新增静态网卡优先规范：建机、配置与连接时先检查 `HyperV-Static` 等静态内部交换机，存在则优先挂载固定 MAC 第二网卡 `StaticNet`、配置客体静态 IP（不干扰 `Default Switch` 外网路由），并在 `Notes` 与日常连接中优先使用静态 IP。
- 修复 `New-VM` 目录嵌套与磁盘子目录命名：`New-VM -Path` 改为传入根目录 `(Get-VMHost).VirtualMachinePath`（防止 Hyper-V 自动拼接虚拟机名造成 `<VMName>\<VMName>` 双层嵌套），并统一磁盘目录名为与 `Move-VMStorage` 一致的 `Virtual Hard Disks`。
