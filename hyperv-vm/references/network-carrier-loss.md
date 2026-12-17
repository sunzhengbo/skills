# Linux 客体机休眠/恢复后 `NO-CARRIER` 掉 IP 排查与 `IgnoreCarrierLoss` 配置

## 问题现象

宿主机休眠唤醒、Hyper-V 虚拟机挂起恢复或刚开机前几秒，在 Linux 客体机内执行 `ip a` 时，可能看到 `eth0` 与静态网卡 `eth1` 均处于：

```text
<NO-CARRIER,BROADCAST,MULTICAST,UP> ... state DOWN
```

且两者都只有 `fe80::...` 链路本地 IPv6 地址、**没有 IPv4**（即使 `StaticNet` 已配置静态 IP 也会消失）。

## 根因说明

1. **宿主机交换机短时重连**：宿主机睡眠唤醒时，Hyper-V 内部交换机（`Default Switch`、`HyperV-Static`）重新初始化会产生约 5–10 秒的 `Lost carrier -> Gained carrier` 抖动。
2. **`systemd-networkd` 默认行为**：Ubuntu 20.04 等版本的 `systemd-networkd` 默认 `IgnoreCarrierLoss=no`。一旦检测到 `Lost carrier`，不仅会释放 DHCP 租约（`eth0`），也会立即摘除静态网卡（`eth1`）的静态 IPv4 地址，直到重新 `Gained carrier` 后才挂回。

## 处理方法

### 1. 临时恢复（若已处于运行态但尚未恢复）

等待 5–10 秒让 Hyper-V 交换机完成重连后再检查 `ip a`，或手动触发网络重载：

```bash
sudo networkctl reconfigure eth0 eth1
# 或
sudo netplan apply
```

### 2. 永久保活：为静态网卡配置 `IgnoreCarrierLoss=yes`

Ubuntu 20.04 的 `netplan.io` 尚不支持 `ignore-carrier` 配置项，可通过 `systemd-networkd` 的 drop-in 覆盖文件为静态网卡（假设 netplan 接口名为 `static-lan`，实际文件名以 `/run/systemd/network/` 下生成的为准）启用载波丢失保活：

```bash
# 查看 netplan 生成的静态网卡配置文件名（如 10-netplan-static-lan.network）
ls /run/systemd/network/

# 创建对应同名 .d/override.conf
sudo mkdir -p /etc/systemd/network/10-netplan-static-lan.network.d
sudo tee /etc/systemd/network/10-netplan-static-lan.network.d/override.conf >/dev/null <<'EOF'
[Network]
IgnoreCarrierLoss=yes
EOF

sudo systemctl restart systemd-networkd
networkctl status eth1 --no-pager
```

> **注意**：仅建议对**静态内网网卡**（如接入 `HyperV-Static` 的 `StaticNet`）配置 `IgnoreCarrierLoss=yes`；走 DHCP 的 `Default Switch` 网卡无需设置，以免在交换机重建后保留过期租约而不重发 DHCP 请求。
