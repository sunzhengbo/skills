---
name: hyperv-vm
description: 在 Windows 上创建、配置或管理 Hyper-V 虚拟机时自动触发。读取宿主机 Hyper-V 配置路径（Get-VMHost）并按一机一目录结构存放虚拟机与磁盘、执行命名规范 <系统名>_<版本>_<架构>、优先接入宿主机静态内部交换机（如 HyperV-Static）配置固定 IP、安装来宾扩展与支持手动复制粘贴（增强会话模式）、将登录与凭证及连接与交互信息写入虚拟机本体说明（Notes），并在初始化完成后创建 clean os 快照。
---

# Hyper-V 虚拟机创建与基线规范

在 Windows 上通过 PowerShell（优先 `pwsh`）或协助用户创建、配置 Hyper-V 虚拟机时，严格遵循本规范。

## 一、核心强制规范

1. **存储路径：遵循宿主机 Hyper-V 配置并保持一机一目录**
   - 新建虚拟机前，通过 `(Get-VMHost).VirtualMachinePath` 读取宿主机已配置的默认虚拟机根目录（若未配置或指向受限路径，先向用户确认目标根目录后再继续）。
   - 每台虚拟机独立占一个以实例名命名的子目录，内部结构保持为：
     ```text
     <VirtualMachinePath>\<系统名>_<版本>_<架构>\
     ├── Virtual Machines\       # Hyper-V 自动生成：配置文件(.vmcx/.vmrs/.vmgs)
     ├── Snapshots\              # Hyper-V 自动生成：检查点元数据
     └── Virtual Hard Disks\     # 显式指定或 Move-VMStorage 生成：虚拟磁盘(.vhdx/.avhdx)
     ```
   - 操作已有虚拟机（如查看位置、追加/扩容磁盘或迁移清理）时，直接从 `(Get-VM -Name $VMName).Path`、`ConfigurationLocation`、`SnapshotFileLocation` 及 `Get-VMHardDiskDrive -VMName $VMName` 读取实际配置路径，不假定固定盘符或目录。

2. **命名规范：`<系统名>_<版本>_<架构>`**
   - 示例：`Ubuntu_20.04_x64`、`Ubuntu_24.04_x64`、`Windows_11_x64`、`Debian_13_x64`。
   - 创建前先用 `Get-VM` 检查是否已存在同名实例，避免冲突或误覆盖。

3. **先装扩展与打通复制粘贴，再打 `clean os` 快照**
   - 完成系统安装后，必须先安装来宾扩展/增强工具并验证**手动复制粘贴**可用，最后才能创建名为 **`clean os`** 的基线检查点。

4. **将登录凭证与连接信息记录在虚拟机本体说明（`Notes`）**
   - 必须通过 `Set-VM -Notes` 将账号与连接说明写入**虚拟机本体**（不要只写在某一个检查点的说明里），确保选中虚拟机即可查看且不随快照增删丢失。
   - 固定只记录 **`[登录与凭证]`** 和 **`[连接与交互]`** 两段信息；后续若修改密码或连接方式，必须同步更新 `Notes`。

5. **优先使用静态网卡与固定 IP（存在静态内部交换机时优先接入）**
   - 新建、配置或连接虚拟机前，先用 `Get-VMSwitch` 检查宿主机是否已存在静态内部虚拟交换机（首选约定名 **`HyperV-Static`**，宿主机侧静态网段如 `10.250.250.0/24`、宿主机 `10.250.250.1/24`）。
   - **存在静态内部交换机时（默认优先）**：采用双网卡模式——保留 `Default Switch` 负责外网下载，同时添加第二张固定 MAC 的静态网卡（推荐命名 `StaticNet`、接入 `HyperV-Static`），在客体系统内为该网卡写死静态 IP（不设默认网关与 DNS，以免覆盖 `Default Switch` 外网路由；Linux `netplan` 需按 MAC 分别匹配两张网卡并建议同时设置 `optional: true`，避免 `systemd-networkd-wait-online` 等待默认网关超时拖慢开机）。
   - **静态网卡载波保活与故障排查**：Linux 客体机在宿主机休眠唤醒或开机初期可能出现短暂 `NO-CARRIER` 导致静态 IP 被 `systemd-networkd` 摘除，为静态网卡补充 `IgnoreCarrierLoss=yes` 及排查细节见 [references/network-carrier-loss.md](references/network-carrier-loss.md)。
   - **连接与 `Notes` 优先级**：连接已建虚拟机或填写 `Notes` 的 `[连接与交互]` 时，有静态网卡/固定 IP 就**优先提供并使用静态 IP**；仅当不存在静态网卡时才回退使用 `Default Switch` 的动态 DHCP IP。

---

## 二、标准建机与初始化流程

### 1. 创建虚拟机（一机一目录）

```powershell
$VMHost = Get-VMHost
$VMBase = $VMHost.VirtualMachinePath
if ([string]::IsNullOrWhiteSpace($VMBase)) {
    throw "未检测到宿主机 Hyper-V 默认虚拟机路径，请先配置 Set-VMHost -VirtualMachinePath 或向用户确认存储根目录。"
}

$VMName = "<系统名>_<版本>_<架构>"
$VMRoot = Join-Path $VMBase $VMName
$VhdDir = Join-Path $VMRoot "Virtual Hard Disks"
New-Item -ItemType Directory -Force -Path $VhdDir | Out-Null

# 注意：New-VM 的 -Path 传宿主机根目录 $VMBase（Hyper-V 会自动拼接 \<VMName>，传 $VMRoot 会导致双层嵌套）
New-VM -Name $VMName `
       -MemoryStartupBytes 4GB `
       -Generation 2 `
       -Path $VMBase `
       -NewVHDPath (Join-Path $VhdDir "$VMName.vhdx") `
       -NewVHDSizeBytes 40GB

# 启用来宾服务接口及全部集成服务
Get-VMIntegrationService -VMName $VMName |
  Where-Object { -not $_.Enabled } |
  Enable-VMIntegrationService
```

按需配置 CPU、网络交换机（`Get-VMSwitch`）、挂载安装 ISO（`Add-VMDvdDrive`）与 UEFI 安全启动策略（Linux 发行版按需使用 `Set-VMFirmware -SecureBootTemplate "MicrosoftUEFICertificateAuthority"` 或关闭安全启动）。若宿主机存在 `HyperV-Static` 等静态内部交换机，优先为虚拟机追加第二张静态网卡并指定固定 MAC：

```powershell
if (Get-VMSwitch -Name "HyperV-Static" -ErrorAction SilentlyContinue) {
    Add-VMNetworkAdapter -VMName $VMName -Name "StaticNet" -SwitchName "HyperV-Static" -StaticMacAddress "<12位静态MAC>"
}
```

### 2. 安装扩展并验证手动复制粘贴

1. **宿主机侧检查增强会话**：
   ```powershell
   Get-VMHost | Select-Object EnableEnhancedSessionMode
   # 若为 False，执行：Set-VMHost -EnableEnhancedSessionMode $true
   ```
2. **客体系统侧配置**：
   - **Windows 客体**：确认系统驱动与 Hyper-V 集成服务正常运行；通过“增强会话”连接并确认剪贴板共享勾选，实测宿主机与虚拟机之间手动复制粘贴文本成功。
   - **Linux 客体（如 Ubuntu）**：
     - 安装集成内核工具（如 `linux-cloud-tools-virtual` / `linux-tools-virtual`），确认 `hv_vmbus`、`hv_utils`、`hv_storvsc`、`hv_netvsc` 已加载。
     - **桌面版**：配置增强会话支持（安装并配置 `xrdp` + Hyper-V Socket 传输，宿主机侧执行 `Set-VM -VMName $VMName -EnhancedSessionTransportType HvSocket`），通过增强会话登录并实测手动复制粘贴可用。
     - **Server 无桌面版**：基础文本控制台不支持剪贴板粘贴，需确保 `openssh-server` 已安装启用并网络可达，确认可通过宿主机终端 SSH 进行复制粘贴。

### 3. 写入虚拟机本体说明（`Notes`）

在系统初始化完成后，将登录凭证与连接方式写入虚拟机本体的 `Notes`（`Set-VM -Name $VMName -Notes ...`，仅限本地测试机；不要仅写在检查点里）：

```powershell
$notes = @"
[登录与凭证]
用户名: <username>
密码: <plaintext-password-or-(空密码)>
SSH 免密: <如：已注入 $env:USERPROFILE\.ssh\id_rsa.pub（Linux 适用）>
sudo 权限: <如：免密 (NOPASSWD:ALL)（Linux 适用）>

[连接与交互]
主机名: <hostname（Linux 适用）>
网络: <有静态网卡时优先写：Default Switch (DHCP 上网) + HyperV-Static (固定内网 <Static-IP>/24)；否则写 Default Switch (DHCP)>
连接方式: <优先填写静态 IP（如 ssh <user>@<Static-IP>）；无静态网卡时填写 <ssh <user>@<VM-IP> / Hyper-V 管理器控制台>>
复制粘贴: <通过 SSH 终端 / 增强会话 / Hyper-V 剪贴板重定向>
"@

Set-VM -Name $VMName -Notes $notes
Get-VM -Name $VMName | Select-Object Name, Notes | Format-List
```

### 4. 创建 `clean os` 基线快照

在系统初始化、扩展安装及复制粘贴全部验证完成后（建议清理临时安装缓存并关闭或处于干净状态），创建基线快照：

```powershell
Checkpoint-VM -Name $VMName -SnapshotName "clean os"
Get-VMSnapshot -VMName $VMName | Select-Object Name, CreationTime, ParentSnapshotName
```

---

## 三、禁止事项

- 禁止跳过 `Get-VMHost` / `Get-VM` 路径读取而硬编码或未经用户确认随意写入非目标存储路径。
- 禁止偏离 `<系统名>_<版本>_<架构>` 命名规范（除非用户当次明确要求特殊名称）。
- 禁止跳过扩展安装/复制粘贴验证直接结束，或漏建 `clean os` 快照。
- 禁止遗漏更新虚拟机本体说明（`Notes`），或仅把账号/连接信息写在某个检查点说明里。

---

## 技能维护与版本变更记录

每次修改本技能（包括 `SKILL.md`、`references/` 规范文档或 `scripts/` 脚本）时，必须同步更新同目录下的 [CHANGELOG.md](CHANGELOG.md)（以 `# 版本变更说明` 为 H1、日期 `## YYYY-MM-DD` 为 H2、无序列表记录变更项）。
