#!/usr/bin/env python3
"""
Claude Code 任务状态监控钩子
自动检测 Claude Code 进程状态，实时控制红绿灯

功能：
1. 检测 Claude Code 进程启动/运行/结束
2. 根据输出内容判断状态（思考/执行/等待/完成/出错）
3. 自动调用 claude_traffic.py 切换灯色

用法：
  python claude_hooks.py monitor     # 启动监控模式（持续监听Claude进程）
  python claude_hooks.py wrap <命令>  # 包装模式（运行命令并跟踪状态）
"""

import sys
import os
import time
import json
import subprocess
import threading
import queue
import re
import signal

# ========== 配置 ==========
# claude_traffic.py 的路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TRAFFIC_SCRIPT = os.path.join(SCRIPT_DIR, "claude_traffic.py")

# 轮询间隔（秒）
POLL_INTERVAL = 1

# ========== 状态管理 ==========
class ClaudeStateManager:
    """Claude Code 状态管理器"""
    
    def __init__(self):
        self.current_state = "idle"  # idle/thinking/working/waiting/done/error
        self.claude_processes = []   # 当前运行的Claude进程列表
        self.running = True
    
    def set_light(self, state):
        """调用 claude_traffic.py 切换灯色"""
        if state == self.current_state:
            return  # 状态没变，跳过
        
        self.current_state = state
        try:
            result = subprocess.run(
                [sys.executable, TRAFFIC_SCRIPT, state],
                capture_output=True, text=True, timeout=5
            )
            print(f"  🚦 灯色已切换: {state}")
        except Exception as e:
            print(f"  ⚠️ 灯色切换失败: {e}")
    
    def stop(self):
        self.running = False


# ========== 监控模式 1: 进程监控 ==========
def monitor_mode():
    """
    监控模式：持续检测系统中是否有 Claude Code 进程在运行
    适用于 VS Code 插件形式运行的 Claude Code
    """
    print("=" * 50)
    print("🔍 Claude Code 红绿灯监控启动")
    print("   正在监控 Claude Code 进程...")
    print("   按 Ctrl+C 停止监控")
    print("=" * 50)
    
    manager = ClaudeStateManager()
    manager.set_light("idle")  # 初始空闲状态
    
    def signal_handler(sig, frame):
        print("\n⏹ 停止监控")
        manager.running = False
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    last_state = "idle"
    
    while manager.running:
        try:
            # 检测 Claude Code 进程
            claude_running = False
            
            # 方法1: 通过进程名检测
            if sys.platform == "win32":
                # Windows
                result = subprocess.run(
                    'tasklist /FI "IMAGENAME eq node.exe" /FO CSV /NH',
                    capture_output=True, text=True, shell=True
                )
                # 检查是否有 claude 相关的 node 进程
                claude_processes = [
                    line for line in result.stdout.split('\n')
                    if 'claude' in line.lower()
                ]
                claude_running = len(claude_processes) > 0
                
                # 也检查 cmd 窗口标题
                result2 = subprocess.run(
                    'tasklist /FI "WINDOWTITLE eq *claude*" /FO CSV /NH',
                    capture_output=True, text=True, shell=True
                )
                if 'claude' in result2.stdout.lower():
                    claude_running = True
            else:
                # Linux/Mac
                result = subprocess.run(
                    'ps aux | grep -i claude | grep -v grep',
                    capture_output=True, text=True, shell=True
                )
                claude_running = len(result.stdout.strip()) > 0
            
            # 根据进程状态更新灯色
            if claude_running:
                if last_state != "working":
                    manager.set_light("working")
                    last_state = "working"
            else:
                if last_state not in ["idle", "done"]:
                    time.sleep(3)  # 等待3秒确认进程真的退出了
                    # 再次检查
                    if sys.platform == "win32":
                        result = subprocess.run(
                            'tasklist /FI "IMAGENAME eq node.exe" /FO CSV /NH',
                            capture_output=True, text=True, shell=True
                        )
                        claude_processes = [
                            line for line in result.stdout.split('\n')
                            if 'claude' in line.lower()
                        ]
                        still_running = len(claude_processes) > 0
                    else:
                        result = subprocess.run(
                            'ps aux | grep -i claude | grep -v grep',
                            capture_output=True, text=True, shell=True
                        )
                        still_running = len(result.stdout.strip()) > 0
                    
                    if not still_running:
                        manager.set_light("idle")
                        last_state = "idle"
            
            time.sleep(POLL_INTERVAL)
            
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"⚠️ 监控异常: {e}")
            time.sleep(POLL_INTERVAL)


# ========== 监控模式 2: 包裹命令 ==========
def wrap_mode(command_args):
    """
    包裹模式：运行一个命令，并跟踪其状态
    适用于在终端中直接运行 Claude Code
    
    用法: python claude_hooks.py wrap claude "请帮我..."
    """
    if not command_args:
        print("❌ 请指定要运行的命令")
        print("用法: python claude_hooks.py wrap <命令>")
        sys.exit(1)
    
    command = " ".join(command_args) if len(command_args) > 1 else command_args[0]
    
    print("=" * 50)
    print(f"🚦 Claude Code 任务追踪")
    print(f"   命令: {command}")
    print("=" * 50)
    
    manager = ClaudeStateManager()
    
    # 1. 开始: 设置为 thinking
    manager.set_light("thinking")
    print("🔄 启动中...")
    
    # 2. 启动进程
    process = subprocess.Popen(
        command_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        universal_newlines=True
    )
    
    # 3. 实时读取输出，检测状态变化
    output_queue = queue.Queue()
    waiting_patterns = [
        r'\?',                     # 问号
        r'continue',              # 是否继续
        r'[Y/n]',                 # 确认提示
        r'确认',                  # 中文确认
        r'请.*输入',              # 请输入
        r'请.*选择',              # 请选择
        r'Do you want to',        # 英文确认
        r'Are you sure',          # 确认
        r'Proceed',               # 继续
        r'approve',               # 批准
    ]
    
    def read_output():
        """读取进程输出并分析状态"""
        thinking_patterns = [
            r'思考',
            r'分析',
            r'thinking',
            r'analyzing',
        ]
        
        for line in process.stdout:
            print(line, end='')  # 实时打印输出
            
            # 检测是否需要等待确认
            if manager.current_state == "working":
                for pattern in waiting_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        manager.set_light("waiting")
                        break
            
            # 检测思考中
            elif manager.current_state != "thinking":
                for pattern in thinking_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        manager.set_light("thinking")
                        break
    
    # 启动输出读取线程
    output_thread = threading.Thread(target=read_output, daemon=True)
    output_thread.start()
    
    # 4. 等待进程结束
    process.wait()
    
    # 5. 检查退出码
    if process.returncode == 0:
        print("\n" + "=" * 50)
        print("✅ 任务完成")
        print("=" * 50)
        manager.set_light("done")
    else:
        print("\n" + "=" * 50)
        print(f"❌ 任务出错 (退出码: {process.returncode})")
        print("=" * 50)
        manager.set_light("error")
    
    # 6. 保持 done 状态几秒后回到 idle
    time.sleep(3)
    manager.set_light("idle")


# ========== 钩子函数（可直接导入使用） ==========
class ClaudeHooks:
    """
    Claude Code 钩子类
    可以直接在 Python 代码中导入使用
    
    用法:
        from claude_hooks import ClaudeHooks
        hooks = ClaudeHooks()
        hooks.on_task_start("写一个排序算法")
        hooks.on_task_thinking()
        hooks.on_task_working()
        hooks.on_task_waiting("需要确认参数")
        hooks.on_task_complete()
        hooks.on_task_error("超时")
    """
    
    def __init__(self):
        self.task_name = ""
        self.start_time = None
    
    def _run_script(self, state):
        """执行控制脚本"""
        try:
            subprocess.run(
                [sys.executable, TRAFFIC_SCRIPT, state],
                capture_output=True, timeout=5
            )
        except:
            pass
    
    def on_task_start(self, task_name=""):
        """任务开始"""
        self.task_name = task_name
        self.start_time = time.time()
        self._run_script("thinking")
        print(f"🚦 [Claude灯] 🧠 任务开始: {task_name}")
    
    def on_task_thinking(self):
        """任务思考中"""
        self._run_script("thinking")
        print("🚦 [Claude灯] 🔴 思考中")
    
    def on_task_working(self):
        """任务执行中"""
        self._run_script("working")
        print("🚦 [Claude灯] 🔴🟡 执行中")
    
    def on_task_waiting(self, reason=""):
        """任务等待确认"""
        self._run_script("waiting")
        print(f"🚦 [Claude灯] 🟡 等待确认: {reason}")
    
    def on_task_complete(self):
        """任务完成"""
        self._run_script("done")
        elapsed = time.time() - self.start_time if self.start_time else 0
        print(f"🚦 [Claude灯] 🟢 完成! 耗时: {elapsed:.1f}秒")
    
    def on_task_error(self, error_msg=""):
        """任务出错"""
        self._run_script("error")
        print(f"🚦 [Claude灯] 🔴 出错: {error_msg}")


# ========== 命令行入口 ==========
def main():
    if len(sys.argv) < 2:
        print("用法:")
        print(f"  python {sys.argv[0]} monitor           # 监控模式（持续检测Claude进程）")
        print(f"  python {sys.argv[0]} wrap <命令>        # 包裹模式（运行命令并跟踪）")
        print(f"  python {sys.argv[0]} hook <状态>        # 单次钩子调用")
        print("")
        print("示例:")
        print(f"  python {sys.argv[0]} monitor")
        print(f"  python {sys.argv[0]} wrap claude 请帮我写个排序算法")
        print(f"  python {sys.argv[0]} hook thinking")
        sys.exit(1)
    
    mode = sys.argv[1].lower()
    
    if mode == "monitor":
        # 监控模式：后台运行，持续监控Claude进程
        monitor_mode()
    
    elif mode == "wrap":
        # 包裹模式：运行命令并追踪状态
        if len(sys.argv) < 3:
            print("❌ 请指定要运行的命令")
            sys.exit(1)
        wrap_mode(sys.argv[2:])
    
    elif mode == "hook":
        # 单次钩子调用
        if len(sys.argv) < 3:
            print("❌ 请指定状态: thinking/working/waiting/done/error")
            sys.exit(1)
        hooks = ClaudeHooks()
        state = sys.argv[2].lower()
        # 直接调用对应方法
        TRAFFIC_SCRIPT = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 
            "claude_traffic.py"
        )
        try:
            subprocess.run(
                [sys.executable, TRAFFIC_SCRIPT, state],
                capture_output=True, timeout=5
            )
            print(f"✅ 灯色已设置: {state}")
        except Exception as e:
            print(f"❌ 设置失败: {e}")
    
    else:
        print(f"❌ 未知模式: {mode}")
        print("可用模式: monitor / wrap / hook")


if __name__ == "__main__":
    main()