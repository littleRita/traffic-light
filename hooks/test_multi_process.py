#!/usr/bin/env python3
"""
多进程测试脚本
模拟多个Claude进程同时运行，验证灯的状态是否正确
"""

import sys
import os
import json
import time
import subprocess
import threading

# 添加路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HANDLER_SCRIPT = os.path.join(SCRIPT_DIR, "claude_hook_handler.py")
STATE_FILE = os.path.join(SCRIPT_DIR, ".hook_state")

def clear_state():
    """清空状态文件"""
    try:
        os.remove(STATE_FILE)
        print("✅ 已清空状态文件")
    except:
        pass

def read_state():
    """读取当前状态"""
    try:
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    except:
        return {}

def simulate_hook_event(event_name, session_id=None):
    """模拟一个hook事件"""
    input_data = {"hook_event_name": event_name}
    
    # 通过stdin传递JSON
    input_json = json.dumps(input_data)
    
    try:
        result = subprocess.run(
            [sys.executable, HANDLER_SCRIPT],
            input=input_json,
            capture_output=True,
            text=True,
            timeout=5
        )
        
        # 读取状态
        state = read_state()
        sessions = state.get("sessions", {})
        
        return {
            "success": result.returncode == 0,
            "sessions_count": len(sessions),
            "sessions": list(sessions.keys())
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def test_scenario_1():
    """测试场景1: 单进程正常流程"""
    print("\n" + "="*60)
    print("测试场景1: 单进程正常流程")
    print("="*60)
    
    clear_state()
    
    # 1. SessionStart
    print("\n1. SessionStart - 启动会话")
    result = simulate_hook_event("SessionStart")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 2. UserPromptSubmit
    print("\n2. UserPromptSubmit - 用户提交问题")
    result = simulate_hook_event("UserPromptSubmit")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 3. PreToolUse
    print("\n3. PreToolUse - 开始使用工具")
    result = simulate_hook_event("PreToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 4. PostToolUse
    print("\n4. PostToolUse - 工具使用完成")
    result = simulate_hook_event("PostToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 5. Stop
    print("\n5. Stop - 会话结束")
    result = simulate_hook_event("Stop")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    print("\n✅ 场景1完成")

def test_scenario_2():
    """测试场景2: 多进程同时运行"""
    print("\n" + "="*60)
    print("测试场景2: 多进程同时运行")
    print("="*60)
    
    clear_state()
    time.sleep(0.5)
    
    # 模拟3个进程同时启动
    print("\n1. 模拟3个进程同时启动 (SessionStart)")
    results = []
    for i in range(3):
        result = simulate_hook_event("SessionStart")
        results.append(result)
        print(f"   进程{i+1}: 活跃会话数 = {result['sessions_count']}")
    
    state = read_state()
    print(f"\n   总活跃会话数: {len(state.get('sessions', {}))}")
    
    # 进程1开始工作
    print("\n2. 进程1开始工作 (PreToolUse)")
    result = simulate_hook_event("PreToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程2也开始工作
    print("\n3. 进程2也开始工作 (PreToolUse)")
    result = simulate_hook_event("PreToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程1完成工作
    print("\n4. 进程1完成工作 (PostToolUse)")
    result = simulate_hook_event("PostToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程2完成工作
    print("\n5. 进程2完成工作 (PostToolUse)")
    result = simulate_hook_event("PostToolUse")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程3结束
    print("\n6. 进程3结束 (Stop)")
    result = simulate_hook_event("Stop")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程1结束
    print("\n7. 进程1结束 (Stop)")
    result = simulate_hook_event("Stop")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    # 进程2结束
    print("\n8. 进程2结束 (Stop)")
    result = simulate_hook_event("Stop")
    print(f"   活跃会话数: {result['sessions_count']}")
    
    state = read_state()
    print(f"\n   最终活跃会话数: {len(state.get('sessions', {}))}")
    
    print("\n✅ 场景2完成")

def test_scenario_3():
    """测试场景3: 并发压力测试"""
    print("\n" + "="*60)
    print("测试场景3: 并发压力测试 (10个进程)")
    print("="*60)
    
    clear_state()
    time.sleep(0.5)
    
    def run_session(session_num):
        """运行一个会话"""
        # SessionStart
        simulate_hook_event("SessionStart")
        
        # UserPromptSubmit
        simulate_hook_event("UserPromptSubmit")
        
        # PreToolUse
        simulate_hook_event("PreToolUse")
        
        # PostToolUse
        simulate_hook_event("PostToolUse")
        
        # Stop
        simulate_hook_event("Stop")
        
        return f"进程{session_num}"
    
    # 使用线程池并发运行
    threads = []
    results = []
    
    def worker(num):
        result = run_session(num)
        results.append(result)
    
    print("\n启动10个并发进程...")
    start_time = time.time()
    
    for i in range(10):
        t = threading.Thread(target=worker, args=(i+1,))
        threads.append(t)
        t.start()
    
    # 等待所有线程完成
    for t in threads:
        t.join()
    
    elapsed = time.time() - start_time
    
    print(f"\n✅ 所有进程完成 (耗时: {elapsed:.2f}秒)")
    
    # 检查最终状态
    state = read_state()
    sessions = state.get("sessions", {})
    print(f"   最终活跃会话数: {len(sessions)}")
    
    if len(sessions) == 0:
        print("   ✅ 状态清理正确")
    else:
        print(f"   ⚠️  还有 {len(sessions)} 个会话未清理")
        print(f"   会话列表: {list(sessions.keys())}")

def test_scenario_4():
    """测试场景4: 文件锁验证"""
    print("\n" + "="*60)
    print("测试场景4: 文件锁并发安全验证")
    print("="*60)
    
    clear_state()
    time.sleep(0.5)
    
    errors = []
    
    def concurrent_update(thread_id):
        """并发更新状态"""
        try:
            for i in range(5):
                simulate_hook_event("SessionStart")
                simulate_hook_event("Stop")
        except Exception as e:
            errors.append(f"线程{thread_id}: {str(e)}")
    
    print("\n启动20个线程并发更新状态...")
    threads = []
    
    for i in range(20):
        t = threading.Thread(target=concurrent_update, args=(i+1,))
        threads.append(t)
        t.start()
    
    for t in threads:
        t.join()
    
    if errors:
        print(f"\n❌ 发现 {len(errors)} 个错误:")
        for error in errors[:5]:  # 只显示前5个
            print(f"   {error}")
    else:
        print("\n✅ 所有并发操作成功完成，无错误")
    
    # 检查状态文件是否完整
    state = read_state()
    if "sessions" in state and "last_status" in state:
        print("✅ 状态文件结构完整")
    else:
        print("⚠️  状态文件结构可能损坏")

def main():
    print("="*60)
    print("Claude Code 红绿灯 - 多进程测试套件")
    print("="*60)
    
    try:
        # 运行所有测试场景
        test_scenario_1()
        test_scenario_2()
        test_scenario_3()
        test_scenario_4()
        
        print("\n" + "="*60)
        print("✅ 所有测试完成!")
        print("="*60)
        
    except KeyboardInterrupt:
        print("\n\n⚠️  测试被中断")
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()