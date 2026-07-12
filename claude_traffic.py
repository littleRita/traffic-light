#!/usr/bin/env python3
"""
Claude Code 红绿灯控制脚本
通过USB串口控制ESP8266红绿灯 - 即插即用，无需配置

用法:
  python claude_traffic.py thinking    # 🔴 思考中
  python claude_traffic.py working     # 🔴🟡 执行中
  python claude_traffic.py waiting     # 🟡 等待确认
  python claude_traffic.py done        # 🟢 完成
  python claude_traffic.py idle        # 🟢 空闲
  python claude_traffic.py error       # 🔴 出错
  python claude_traffic.py status      # 查看当前状态
  python claude_traffic.py scan        # 扫描所有串口设备
"""

import sys
import time
import serial
import serial.tools.list_ports

# 修复 Windows GBK 编码下 emoji 输出问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ========== 配置 ==========
BAUD_RATE = 115200
TIMEOUT = 2

# ========== 状态映射 ==========
STATUS_MAP = {
    "thinking": "🧠 思考中",
    "working":  "⚙️  执行中",
    "waiting":  "⏳ 等待确认",
    "done":     "✅ 完成",
    "idle":     "💤 空闲",
    "error":    "❌ 出错",
}

VALID_COMMANDS = list(STATUS_MAP.keys()) + ["status", "scan", "help"]


def scan_ports():
    """扫描并显示所有可用的串口设备"""
    ports = serial.tools.list_ports.comports()
    if not ports:
        print("没有检测到任何串口设备")
        return None
    
    print(f"发现 {len(ports)} 个串口设备:")
    print("-" * 60)
    for i, port in enumerate(ports, 1):
        print(f"  {i}. {port.device}")
        print(f"     名称: {port.description}")
        if port.hwid:
            print(f"     硬件ID: {port.hwid}")
    print("-" * 60)
    return ports


def find_esp8266():
    """
    自动查找ESP8266设备
    返回: (端口号, 成功/失败)
    """
    ports = serial.tools.list_ports.comports()
    if not ports:
        return None, False
    
    # 1. 按名称匹配已知的USB转串口芯片
    candidates = []
    for p in ports:
        desc = p.description.lower()
        hwid = p.hwid.lower() if p.hwid else ""
        if any(k in desc or k in hwid for k in [
            "ch340", "ch341", "usb-serial", "usb serial",
            "cp210", "cp210x", "silicon labs", "siliconlabs",
            "ftdi", "ch340g", "ch340c"
        ]):
            candidates.append(p)
    
    # 2. 遍历候选端口，发命令测试
    for p in candidates:
        try:
            with serial.Serial(p.device, BAUD_RATE, timeout=2) as ser:
                time.sleep(0.3)
                ser.reset_input_buffer()
                ser.write(b"status\n")
                time.sleep(0.3)
                resp = ser.read_all().decode('utf-8', 'ignore')
                if "STATUS:" in resp or "OK:" in resp:
                    return p.device, True
        except:
            continue
    
    # 3. 如果名称没匹配到，在所有端口上尝试
    for p in ports:
        try:
            with serial.Serial(p.device, BAUD_RATE, timeout=2) as ser:
                time.sleep(0.2)
                ser.reset_input_buffer()
                ser.write(b"status\n")
                time.sleep(0.3)
                resp = ser.read_all().decode('utf-8', 'ignore')
                if "STATUS:" in resp:
                    return p.device, True
        except:
            continue
    
    return None, False


def send_command(port, command):
    """发送命令到ESP8266并返回响应"""
    try:
        with serial.Serial(port, BAUD_RATE, timeout=TIMEOUT) as ser:
            time.sleep(0.3)
            ser.reset_input_buffer()
            ser.write((command + "\n").encode())
            time.sleep(0.3)
            
            response = ""
            while ser.in_waiting:
                line = ser.readline().decode('utf-8', 'ignore').strip()
                if line:
                    response += line + "\n"
            return response.strip()
    except serial.SerialException as e:
        if "PermissionError" in str(e) or "拒绝访问" in str(e):
            return "ERROR:PORT_BUSY"
        return f"ERROR:{e}"
    except Exception as e:
        return f"ERROR:{e}"


def main():
    if len(sys.argv) < 2:
        print("❌ 请指定状态参数")
        print(f"用法: python {sys.argv[0]} <状态>")
        print(f"状态: {' / '.join(VALID_COMMANDS)}")
        sys.exit(1)

    cmd = sys.argv[1].lower()
    
    if cmd == "help":
        print("\n=== Claude Code 红绿灯控制 ===")
        print(f"用法: python {sys.argv[0]} <状态>\n")
        print("状态说明:")
        print("  thinking  - 🔴 红灯常亮     → Claude正在思考")
        print("  working   - 🔴🟡 红黄交替   → Claude正在执行")
        print("  waiting   - 🟡 黄灯闪烁     → 需要你的确认")
        print("  done      - 🟢 绿灯闪烁     → 任务完成")
        print("  idle      - 🟢 绿灯常亮     → 空闲等待任务")
        print("  error     - 🔴 红灯闪烁     → 出错了")
        print("  status    - 查看当前状态")
        print("  scan      - 扫描串口设备")
        return
    
    if cmd == "scan":
        scan_ports()
        return
    
    if cmd not in VALID_COMMANDS:
        print(f"❌ 未知状态: {cmd}")
        print(f"可用状态: {' / '.join(VALID_COMMANDS)}")
        sys.exit(1)
    
    # 自动查找ESP8266
    port, found = find_esp8266()
    if not found:
        print("❌ 未检测到ESP8266设备")
        print("   请检查:")
        print("   1. 设备是否通过USB连接")
        print("   2. CH340驱动是否已安装")
        print("   3. 运行 'python claude_traffic.py scan' 查看所有串口设备")
        
        # 给用户一个重试的机会
        print("\n🔍 尝试在所有串口上搜索ESP8266...")
        for try_port in [f"COM{i}" for i in range(1, 21)]:
            result = send_command(try_port, "status")
            if result and "STATUS:" in result:
                port = try_port
                found = True
                print(f"✅ 在 {port} 找到ESP8266")
                break
            elif result and result != "ERROR:PORT_BUSY":
                time.sleep(0.1)  # 避免太快
        
        if not found:
            print("❌ 仍未找到，请确认设备已连接")
            sys.exit(1)
    
    # 发送命令
    result = send_command(port, cmd)
    
    if cmd == "status":
        if result:
            # 解析状态
            status_raw = result.replace("STATUS:", "").strip()
            emoji = STATUS_MAP.get(status_raw, "")
            print(f"📊 当前状态: {status_raw} {emoji}")
        else:
            print("📊 状态: 未知")
    else:
        if "ERROR:PORT_BUSY" in result:
            print("❌ 串口被占用！请关闭 Arduino IDE 的串口监视器")
        elif "ERROR" in result:
            print(f"❌ 失败: {result}")
        else:
            emoji = STATUS_MAP.get(cmd, "")
            print(f"✅ {cmd} {emoji}")


if __name__ == "__main__":
    main()