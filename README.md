# 🚦 Claude Code 红绿灯指示器

> 让 Claude Code 的每一次思考、执行与完成，都在你的桌面上看得见。

一个基于 **ESP8266 + USB 串口** 的物理状态指示灯系统。通过官方 Hook 或进程监控，将 Claude Code 的实时工作状态映射为交通灯的三色物理信号：

| 灯色 | 状态 | 含义 |
|------|------|------|
| 🔴 红灯常亮 | **thinking** | Claude 正在推理/思考 |
| 🔴🟡 红黄交替 | **working** | Claude 正在调用工具/执行操作 |
| 🟡 黄灯闪烁 | **waiting** | 等待用户确认/输入 |
| 🟢 绿灯闪烁 | **done** | 任务完成 |
| 🟢 绿灯常亮 | **idle** | 空闲待命 |
| 🔴 红灯闪烁 | **error** | 发生错误 |

---

## 📁 代码分类与目录结构

本项目由**三层架构**组成，代码已按职责清晰分类：

```
traffic_light/
├── firmware/                   ← 【固件层】嵌入式硬件代码
│   └── traffic_light.ino       # ESP8266 Arduino 固件
│
├── hooks/                      ← 【钩子层】PC 端状态感知与驱动
│   ├── claude_traffic.py       # 串口驱动：发现设备、发送指令
│   ├── claude_hook_handler.py  # 官方 Hook 处理器（多进程安全）
│   ├── claude_hooks.py         # 进程监控钩子（备选方案）
│   └── test_multi_process.py   # 多进程并发测试套件
│
├── docs/                       ← 【文档层】设计指南
│   └── MULTI_PROCESS_GUIDE.md  # 多进程并发支持说明
│
├── .gitignore
└── README.md                   # 本文件
```

---

## 🔧 一、什么是固件代码？

**固件（Firmware）** 是烧录在 ESP8266 微控制器中的嵌入式程序，直接驱动 GPIO 控制红、黄、绿三色 LED。它是整个系统的“物理执行末端”。

### 文件：`firmware/traffic_light.ino`

#### 核心职责
1. **串口通信**：通过 Micro-USB 数据线接收 PC 传来的文本命令（如 `thinking`、`done`）。
2. **状态机**：维护 6 种任务状态（`IDLE / THINKING / WORKING / WAITING / DONE / ERROR`）。
3. **PWM/数字输出**：控制 GPIO0/4/5 的高低电平，点亮或熄灭对应 LED。
4. **动态效果**：在 `loop()` 中通过非阻塞 `millis()` 定时器实现闪烁、交替等动态灯效。

#### 关键设计
- **纯串口、零配置**：无需 WiFi、无需网络，插上 USB 即可通信。
- **非阻塞闪烁**：`updateBlink()` 使用 `millis()` 差值判断，避免 `delay()` 阻塞串口命令响应。
- **自恢复**：`done` 状态闪烁 6 次后自动回到 `idle`，无需人工干预。
- **即插即用波特率**：115200，兼容绝大多数 CH340/CP2102 转串口芯片。

#### 硬件接线
```text
交通灯 R (红灯)  →  D1 (GPIO5)
交通灯 Y (黄灯)  →  D2 (GPIO4)
交通灯 G (绿灯)  →  D3 (GPIO0)
交通灯 GND      →  ESP8266 GND
```

---

## 🪝 二、什么是 Hook 的设计？

**Hook（钩子）** 是 PC 端感知 Claude Code 状态变化并驱动硬件的“桥梁层”。本系统提供了**两种 Hook 方案**，互为补充：

### 方案 A：官方 Hook 处理器（推荐）
**文件：`hooks/claude_hook_handler.py`**

这是与 Claude Code 官方 Hook 机制对接的入口。Claude Code 在关键生命周期节点会通过 `stdin` 向该脚本发送 JSON 事件，脚本解析后驱动红绿灯。

#### 支持的事件映射
| Claude 事件 | 灯状态 | 说明 |
|-------------|--------|------|
| `SessionStart` | 🟢 idle | 会话启动，注册进程 |
| `UserPromptSubmit` | 🔴 thinking | 用户提交问题，开始推理 |
| `PreToolUse` | 🔴🟡 working | 即将调用工具，进入执行态 |
| `PostToolUse` | 🔴 thinking | 工具调用结束，回到推理态 |
| `Stop` | 🟢 done / idle | 会话结束，注销进程 |

#### 多进程安全设计
- **文件锁（File Lock）**：跨平台原子锁（Windows `msvcrt.locking` / Linux `fcntl.flock`），防止多个 Claude 进程同时改写状态文件。
- **会话 ID（Session UUID）**：每个 Claude 进程启动时生成 8 位 UUID，精确区分不同实例。
- **超时清理**：超过 10 秒未心跳更新的会话自动被清理，防止“僵尸会话”锁死状态。
- **全局状态仲裁**：只有当**所有**会话都结束时，灯才会从 `done` 回到 `idle`。

### 方案 B：进程监控钩子（备选）
**文件：`hooks/claude_hooks.py`**

当无法使用官方 Hook 时（如 VS Code 插件模式、旧版本 Claude），该脚本通过**轮询系统进程表**来推断 Claude 的运行状态。

#### 两种监控模式
1. **Monitor 模式**：后台持续运行，每秒扫描 `node.exe` / `claude` 进程。存在即 `working`，消失即 `idle`。
2. **Wrap 模式**：将 Claude 命令包裹起来，通过实时读取 stdout/stderr 内容中的关键词（如 `思考`、`确认`、`analyzing`）来推断状态。

#### 状态推断关键词
- 思考：`思考`、`analyzing`、`thinking`
- 等待确认：`?`、`continue`、`确认`、`Do you want to`

### 底层驱动脚本
**文件：`hooks/claude_traffic.py`**

无论上层使用哪种 Hook，最终都通过该脚本与硬件通信：
- **自动扫描串口**：通过 `pyserial` 枚举所有 COM 端口，按名称（CH340/CP2102/FTDI）和“握手测试”双重匹配定位 ESP8266。
- **容错重试**：端口被占用时提示关闭 Arduino IDE 串口监视器；未检测到设备时自动遍历 `COM1~COM20`。
- **零配置**：无需手动指定 COM 口号，真正的“即插即用”。

---

## 🧠 三、整个方案的原理

### 系统架构图

```
┌─────────────────────────────────────────────────────────────┐
│                        PC 端 (Windows/Linux/Mac)               │
│  ┌──────────────────┐    ┌──────────────────┐                │
│  │  Claude Code 进程 │    │  Claude Code 进程 │  ← 多进程并发  │
│  │  (Session A)      │    │  (Session B)      │                │
│  └────────┬─────────┘    └────────┬─────────┘                │
│           │ stdin JSON events       │                          │
│           ▼                         ▼                          │
│  ┌──────────────────────────────────────────┐               │
│  │     hooks/claude_hook_handler.py          │               │
│  │  • 文件锁（原子操作）                       │               │
│  │  • 会话 ID 表 {uuid: {pid, status, ts}}     │               │
│  │  • 状态仲裁引擎                            │               │
│  └─────────────────────┬──────────────────────┘               │
│                        │  subprocess call                     │
│                        ▼                                      │
│  ┌──────────────────────────────────────────┐               │
│  │      hooks/claude_traffic.py            │               │
│  │  • 扫描 COM 端口 → 发现 ESP8266          │               │
│  │  • 发送文本命令 "thinking\n"              │               │
│  └─────────────────────┬──────────────────────┘               │
│                        │  USB 串口 (115200 baud)              │
└────────────────────────┼──────────────────────────────────────┘
                         │
                         ▼
┌──────────────────────────────────────────┐
│  ESP8266 (NodeMCU / Wemos D1 Mini)       │
│  firmware/traffic_light.ino               │
│  • 串口中断接收命令                        │
│  • 状态机切换 GPIO 电平                    │
│  • millis() 非阻塞闪烁效果                   │
│  • 6 次 done 闪烁后自动 idle               │
└──────────────────────┬───────────────────┘
                       │
                       ▼
              ┌────────┬────────┬────────┐
              │  🔴 R  │  🟡 Y  │  🟢 G  │   ← 物理交通灯
              │ GPIO5  │ GPIO4  │ GPIO0  │
              └────────┴────────┴────────┘
```

### 数据流原理

1. **触发**：Claude Code 执行任务（用户提交问题、调用工具、任务结束）。
2. **感知**：官方 Hook 通过 JSON 事件通知 `claude_hook_handler.py`；或进程监控脚本检测到进程变化。
3. **仲裁**：Handler 将事件翻译为“灯状态语义”，通过文件锁保护下的共享状态文件进行多进程仲裁。
4. **驱动**：调用 `claude_traffic.py` 通过 USB 串口发送纯文本命令（如 `working`）。
5. **执行**：ESP8266 固件解析命令，切换状态机，控制 GPIO 输出，物理灯色随之改变。

### 多进程仲裁算法

```python
# 伪代码：状态仲裁核心逻辑
if 存在任意会话状态 == working:
    显示 working  # 最高优先级
elif 存在任意会话状态 == thinking:
    显示 thinking
elif 存在活跃会话:
    显示 thinking  # 默认兜底
else:
    显示 idle      # 全部结束
```

- **working > thinking > idle**：只要有任何一个进程在调用工具，就显示 `working`；全部结束后才显示 `idle`。
- **会话心跳**：每次事件更新都会刷新 `timestamp`，超过 10 秒未更新视为会话已崩溃，自动清理。

---

## 🚀 快速开始

### 1. 硬件准备

- ESP8266 开发板（NodeMCU / Wemos D1 Mini）
- 3.3V 或 5V 交通灯模块（共阴极）
- Micro-USB 数据线

### 2. 烧录固件

1. 打开 Arduino IDE，安装 **ESP8266 Board Package**。
2. 打开 `firmware/traffic_light.ino`。
3. 选择板子 `NodeMCU 1.0`，端口选择对应 COM 口。
4. 点击上传，烧录完成后打开串口监视器（115200 baud），输入 `help` 测试。

### 3. 安装 PC 端依赖

```bash
pip install pyserial
```

### 4. 配置 Claude Code Hook（推荐）

在 Claude Code 配置目录（如 `~/.claude/`）中添加 Hook 配置，指向：

```bash
python /path/to/traffic_light/hooks/claude_hook_handler.py
```

详细配置方式请参考 Claude Code 官方文档的 Hooks 章节。

### 5. 验证

```bash
# 测试串口驱动
python hooks/claude_traffic.py thinking   # 红灯亮
python hooks/claude_traffic.py done       # 绿灯闪烁
python hooks/claude_traffic.py idle       # 绿灯常亮

# 运行多进程测试
python hooks/test_multi_process.py
```

---

## 📊 测试

### 多进程并发测试

```bash
python hooks/test_multi_process.py
```

包含 4 个测试场景：
1. **单进程正常流**：SessionStart → Submit → PreTool → PostTool → Stop
2. **多进程并发**：3 个进程交替工作/完成，验证状态仲裁
3. **压力测试**：10 个线程并发，验证文件锁强度
4. **文件锁安全**：20 个线程 × 5 次更新，验证无数据损坏

---

## 🛠️ 故障排查

| 现象 | 可能原因 | 解决方式 |
|------|---------|---------|
| 找不到设备 | CH340 驱动未安装 | 安装驱动后重插 USB |
| 串口被占用 | Arduino IDE 串口监视器未关闭 | 关闭串口监视器再运行 |
| 灯不响应命令 | 波特率不匹配 | 确认固件和脚本都是 115200 |
| 多进程状态混乱 | 状态文件损坏 | 删除 `.hook_state` 后重启 |
| 绿灯闪烁后不 idle | 有僵尸会话 | 等待 10 秒超时或手动清状态文件 |

---

## 📜 开源协议

本项目采用 MIT 协议开源。欢迎 Fork、Issue 和 PR。

---

## 🙏 致谢

- 灵感来自 Claude Code 的卓越交互体验
- 硬件设计基于 ESP8266 开源生态
- 多进程锁机制参考跨平台文件锁最佳实践

---

> **“让 AI 的思考过程，像交通灯一样清晰可见。”** 🚦
