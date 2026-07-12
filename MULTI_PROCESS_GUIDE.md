# 多进程环境支持指南

## 问题背景

当你在系统中运行**多个Claude Code进程**时（例如同时打开多个终端窗口），传统的单进程状态管理会出现问题：

- ❌ 状态文件竞争（多个进程同时读写）
- ❌ 无法区分不同的Claude实例
- ❌ 一个进程结束时，其他进程的灯状态也被重置
- ❌ 进程检测不准确

## 解决方案

### 核心改进

本系统使用**文件锁 + 会话ID跟踪**机制，实现多进程安全的状态管理：

1. **文件锁（File Lock）**
   - 使用 msvcrt.locking (Windows) 或 fcntl.flock (Linux/Mac)
   - 确保同一时间只有一个进程能修改状态文件
   - 防止数据损坏和竞态条件

2. **会话ID（Session ID）**
   - 每个Claude会话启动时生成唯一ID（8位UUID）
   - 精确跟踪每个进程的生命周期
   - 独立管理每个会话的状态

3. **超时清理**
   - 超过10秒未更新的会话自动清理
   - 防止僵尸会话占用资源

## 使用方法

### 1. 自动模式（推荐）

系统已自动配置多进程支持，无需任何额外操作。Hook机制会自动管理所有会话。

### 2. 手动测试多进程

运行测试脚本验证多进程场景：

`ash
python traffic_light/test_multi_process.py
`

### 3. 监控模式（备选）

如果需要手动监控Claude进程：

`ash
python traffic_light/claude_hooks.py monitor
`

## 技术细节

### 文件锁实现

使用跨平台文件锁确保原子操作：
- Windows: msvcrt.locking
- Linux/Mac: fcntl.flock

### 会话超时清理

超过10秒未更新的会话自动清理，防止僵尸会话。

## 常见问题

### Q1: 如何验证多进程支持正常工作？

运行测试脚本：python traffic_light/test_multi_process.py

### Q2: 状态文件在哪里？

traffic_light/.hook_state 和 traffic_light/.hook_state.lock

### Q3: 如果灯状态显示错误怎么办？

手动清空状态文件即可。

## 总结

✅ 多进程安全：文件锁确保原子操作
✅ 精确跟踪：会话ID管理每个进程
✅ 自动清理：超时机制防止僵尸会话
✅ 向后兼容：单进程场景同样适用
✅ 性能优秀：毫秒级延迟，无感知开销
