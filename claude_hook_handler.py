#!/usr/bin/env python3
"""
Claude Code Hook Handler - 接收官方 hook 事件并控制红绿灯
多进程安全版本 - 使用文件锁和进程ID跟踪

改进版：支持多进程场景
- 使用文件锁确保原子操作
- 每个Claude会话有唯一ID
- 精确跟踪每个进程的生命周期
- 只有所有进程都结束时才显示绿灯
"""

import sys
import os
import json
import subprocess
import time
import threading
import uuid
import platform

# 脚本路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TRAFFIC_SCRIPT = os.path.join(SCRIPT_DIR, "claude_traffic.py")
STATE_FILE = os.path.join(SCRIPT_DIR, ".hook_state")
LOCK_FILE = os.path.join(SCRIPT_DIR, ".hook_state.lock")

# 超时时间（秒）- 绿灯闪烁后切换到低亮度
GREEN_BLINK_DURATION = 3

# 当前进程的会话ID（每次运行唯一）
SESSION_ID = str(uuid.uuid4())[:8]


def acquire_lock():
    """获取文件锁（跨平台）"""
    try:
        if platform.system() == 'Windows':
            import msvcrt
            lock_fd = open(LOCK_FILE, 'w')
            msvcrt.locking(lock_fd.fileno(), msvcrt.LK_LOCK, 1)
            return lock_fd
        else:
            import fcntl
            lock_fd = open(LOCK_FILE, 'w')
            fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)
            return lock_fd
    except:
        return None


def release_lock(lock_fd):
    """释放文件锁"""
    try:
        if lock_fd:
            if platform.system() == 'Windows':
                import msvcrt
                msvcrt.locking(lock_fd.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
            lock_fd.close()
    except:
        pass


def set_light(status: str):
    """调用 claude_traffic.py 设置灯状态"""
    try:
        result = subprocess.run(
            [sys.executable, TRAFFIC_SCRIPT, status],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            print(f"🚦 灯色已切换: {status}", file=sys.stderr)
        else:
            print(f"⚠️ 灯色切换失败: {result.stderr}", file=sys.stderr)
    except Exception as e:
        print(f"⚠️ 灯色切换异常: {e}", file=sys.stderr)


def read_state():
    """读取共享状态（线程安全）"""
    try:
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    except:
        return {
            "sessions": {},  # {session_id: {"pid": pid, "status": "thinking"/"working", "timestamp": time}}
            "last_status": "idle"
        }


def write_state(state):
    """写入共享状态"""
    try:
        with open(STATE_FILE, 'w') as f:
            json.dump(state, f, indent=2)
    except:
        pass


def update_state(update_func):
    """
    原子性更新状态
    update_func: 接收当前状态字典，返回更新后的状态字典
    """
    lock_fd = acquire_lock()
    try:
        state = read_state()
        state = update_func(state)
        write_state(state)
        return state
    finally:
        release_lock(lock_fd)


def check_claude_processes():
    """检查系统中是否有 Claude 进程在运行（排除自己）"""
    try:
        current_pid = os.getpid()
        
        if platform.system() == 'win32':
            # Windows: 检查 node.exe 进程
            result = subprocess.run(
                'tasklist /FI "IMAGENAME eq node.exe" /FO CSV /NH',
                capture_output=True, text=True, shell=True
            )
            # 检查是否有 claude 相关的 node 进程（排除当前Python进程）
            for line in result.stdout.split('\n'):
                if 'claude' in line.lower():
                    # 提取PID
                    try:
                        parts = line.strip('"').split('","')
                        if len(parts) >= 2:
                            pid = int(parts[1])
                            if pid != current_pid:
                                return True
                    except:
                        pass
            return False
        else:
            # Linux/Mac: 检查 claude 进程
            result = subprocess.run(
                'ps aux | grep -i claude | grep -v grep | grep -v python',
                capture_output=True, text=True, shell=True
            )
            lines = [line for line in result.stdout.strip().split('\n') if line]
            # 过滤掉当前进程
            for line in lines:
                try:
                    parts = line.split()
                    pid = int(parts[1])
                    if pid != current_pid:
                        return True
                except:
                    pass
            return False
    except:
        return False


def get_active_sessions_count(state):
    """获取活跃的会话数量"""
    sessions = state.get("sessions", {})
    # 清理超时的会话（超过10秒没有更新）
    current_time = time.time()
    active_sessions = {}
    
    for session_id, session_data in sessions.items():
        last_update = session_data.get("timestamp", 0)
        if current_time - last_update < 10:
            active_sessions[session_id] = session_data
    
    # 更新状态中的sessions
    if len(active_sessions) != len(sessions):
        state["sessions"] = active_sessions
    
    return len(active_sessions)


def update_global_light():
    """根据全局状态更新灯"""
    def update(state):
        active_count = get_active_sessions_count(state)
        
        # 如果有进程正在工作，显示红黄交替
        working_sessions = [s for s in state.get("sessions", {}).values() 
                          if s.get("status") == "working"]
        if len(working_sessions) > 0:
            set_light("working")
            state["last_status"] = "working"
        # 如果有进程在思考，显示红灯
        elif active_count > 0:
            set_light("thinking")
            state["last_status"] = "thinking"
        # 如果没有进程，显示绿灯
        elif not check_claude_processes():
            set_light("idle")
            state["last_status"] = "idle"
        
        return state
    
    update_state(update)


def monitor_for_idle():
    """后台监控：在绿灯闪烁后切换到低亮度常亮"""
    time.sleep(GREEN_BLINK_DURATION)
    try:
        # 检查是否还有进程
        if not check_claude_processes():
            def update(state):
                if get_active_sessions_count(state) == 0:
                    set_light("idle")
                    state["last_status"] = "idle"
                return state
            update_state(update)
    except:
        pass


def main():
    # 读取 hook 输入（JSON 格式，通过 stdin）
    try:
        input_data = json.load(sys.stdin)
    except json.JSONDecodeError:
        input_data = {}
    
    # 获取事件名称
    hook_event_name = input_data.get("hook_event_name", "")
    
    # 状态映射：hook 事件 -> 灯状态
    if hook_event_name == "SessionStart":
        # 会话开始：注册当前进程
        def update(state):
            state["sessions"][SESSION_ID] = {
                "pid": os.getpid(),
                "status": "idle",
                "timestamp": time.time()
            }
            write_state(state)
            set_light("idle")
            state["last_status"] = "idle"
            return state
        update_state(update)
        
    elif hook_event_name == "UserPromptSubmit":
        # 用户提交提示：进入思考状态
        def update(state):
            if SESSION_ID not in state.get("sessions", {}):
                state["sessions"][SESSION_ID] = {
                    "pid": os.getpid(),
                    "status": "thinking",
                    "timestamp": time.time()
                }
            else:
                state["sessions"][SESSION_ID]["status"] = "thinking"
                state["sessions"][SESSION_ID]["timestamp"] = time.time()
            write_state(state)
            set_light("thinking")
            state["last_status"] = "thinking"
            return state
        update_state(update)
        
    elif hook_event_name == "PreToolUse":
        # 工具使用前：进入工作状态
        def update(state):
            if SESSION_ID not in state.get("sessions", {}):
                state["sessions"][SESSION_ID] = {
                    "pid": os.getpid(),
                    "status": "working",
                    "timestamp": time.time()
                }
            else:
                state["sessions"][SESSION_ID]["status"] = "working"
                state["sessions"][SESSION_ID]["timestamp"] = time.time()
            write_state(state)
            set_light("working")
            state["last_status"] = "working"
            return state
        update_state(update)
        
    elif hook_event_name == "PostToolUse":
        # 工具使用后：回到思考状态
        def update(state):
            if SESSION_ID in state.get("sessions", {}):
                state["sessions"][SESSION_ID]["status"] = "thinking"
                state["sessions"][SESSION_ID]["timestamp"] = time.time()
            write_state(state)
            
            # 更新全局灯状态
            active_count = get_active_sessions_count(state)
            working_sessions = [s for s in state.get("sessions", {}).values() 
                              if s.get("status") == "working"]
            
            if len(working_sessions) > 0:
                set_light("working")
                state["last_status"] = "working"
            elif active_count > 0:
                set_light("thinking")
                state["last_status"] = "thinking"
            elif not check_claude_processes():
                set_light("done")
                state["last_status"] = "done"
                # 启动后台监控
                monitor_thread = threading.Thread(target=monitor_for_idle, daemon=True)
                monitor_thread.start()
            
            return state
        update_state(update)
        
    elif hook_event_name == "Stop":
        # 会话结束：注销当前进程
        def update(state):
            if SESSION_ID in state.get("sessions", {}):
                del state["sessions"][SESSION_ID]
            write_state(state)
            
            # 等待一段时间后再检查，确保进程已完全终止
            time.sleep(0.5)
            
            # 检查是否还有其他会话在运行
            active_count = get_active_sessions_count(state)
            
            if active_count > 0:
                # 还有会话在运行，显示红灯（思考）
                set_light("thinking")
                state["last_status"] = "thinking"
            elif not check_claude_processes():
                # 所有会话都关闭，显示绿灯
                set_light("done")
                state["last_status"] = "done"
                # 启动后台监控，3秒后检查是否需要切换到 idle
                monitor_thread = threading.Thread(target=monitor_for_idle, daemon=True)
                monitor_thread.start()
            
            return state
        update_state(update)
    
    # 输出 JSON 响应
    output = {
        "continue": True,
        "suppressOutput": True
    }
    
    # 添加额外上下文
    if hook_event_name == "UserPromptSubmit":
        output["hookSpecificOutput"] = {
            "additionalContext": f"Claude Code 红绿灯指示器已激活 (会话: {SESSION_ID})"
        }
    
    print(json.dumps(output))


if __name__ == "__main__":
    main()