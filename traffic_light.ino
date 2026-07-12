/*
 * ESP8266 红绿灯 - Claude Code 任务状态指示器
 * 
 * 通信方式：USB串口（通过Micro USB数据线）
 * 不需要WiFi！插上USB就能用
 * 
 * 灯的角色定义：
 *   🔴 红灯 = Claude 正在思考/执行中
 *   🟡 黄灯 = 任务即将完成/等待确认
 *   🟢 绿灯 = 任务完成
 *   
 *   闪烁黄灯 = 等待用户输入/需要确认
 *   红黄交替 = 复杂任务处理中
 *   绿灯闪烁 = 任务已完成
 * 
 * 接线：
 *   交通灯 R (红灯) -> D1 (GPIO5)
 *   交通灯 Y (黄灯) -> D2 (GPIO4)
 *   交通灯 G (绿灯) -> D3 (GPIO0)
 *   交通灯 GND      -> ESP8266 GND
 */

// ============ 引脚定义 ============
const int RED_PIN = 5;    // D1 (GPIO5)
const int YELLOW_PIN = 4; // D2 (GPIO4)
const int GREEN_PIN = 0;  // D3 (GPIO0)

// ============ 状态定义 ============
enum TaskStatus {
  STATUS_IDLE,       // 空闲 - 绿灯常亮
  STATUS_THINKING,   // 思考中 - 红灯常亮
  STATUS_WORKING,    // 执行中 - 红灯+黄灯交替闪烁
  STATUS_WAITING,    // 等待确认 - 黄灯闪烁
  STATUS_DONE,       // 完成 - 绿灯闪烁
  STATUS_ERROR       // 出错 - 红灯闪烁
};

TaskStatus currentStatus = STATUS_IDLE;
unsigned long lastBlinkTime = 0;
bool blinkState = false;

// ============ 灯控制函数 ============
void setLights(bool red, bool yellow, bool green) {
  digitalWrite(RED_PIN, red ? HIGH : LOW);
  digitalWrite(YELLOW_PIN, yellow ? HIGH : LOW);
  digitalWrite(GREEN_PIN, green ? HIGH : LOW);
}

// ============ 状态切换函数 ============
void setStatusThinking() {
  currentStatus = STATUS_THINKING;
  setLights(true, false, false);
  Serial.println("OK:thinking 🔴");
}

void setStatusWorking() {
  currentStatus = STATUS_WORKING;
  lastBlinkTime = millis();
  blinkState = false;
  setLights(true, false, false);
  Serial.println("OK:working 🔴🟡");
}

void setStatusWaiting() {
  currentStatus = STATUS_WAITING;
  lastBlinkTime = millis();
  blinkState = false;
  setLights(false, true, false);
  Serial.println("OK:waiting 🟡");
}

void setStatusDone() {
  currentStatus = STATUS_DONE;
  lastBlinkTime = millis();
  blinkState = false;
  setLights(false, false, true);
  Serial.println("OK:done 🟢");
}

void setStatusIdle() {
  currentStatus = STATUS_IDLE;
  setLights(false, false, true);
  Serial.println("OK:idle 🟢");
}

void setStatusError() {
  currentStatus = STATUS_ERROR;
  lastBlinkTime = millis();
  blinkState = false;
  setLights(true, false, false);
  Serial.println("OK:error 🔴");
}

// ============ 闪烁逻辑 ============
void updateBlink() {
  unsigned long now = millis();
  
  switch (currentStatus) {
    case STATUS_WORKING:
      if (now - lastBlinkTime >= 500) {
        blinkState = !blinkState;
        if (blinkState) setLights(true, false, false);
        else setLights(false, true, false);
        lastBlinkTime = now;
      }
      break;
      
    case STATUS_WAITING:
      if (now - lastBlinkTime >= 1000) {
        blinkState = !blinkState;
        if (blinkState) setLights(false, true, false);
        else setLights(false, false, false);
        lastBlinkTime = now;
      }
      break;
      
    case STATUS_DONE:
      if (now - lastBlinkTime >= 500) {
        blinkState = !blinkState;
        if (blinkState) setLights(false, false, true);
        else setLights(false, false, false);
        lastBlinkTime = now;
        static int blinkCount = 0;
        if (!blinkState) blinkCount++;
        if (blinkCount >= 6) {
          blinkCount = 0;
          setStatusIdle();
        }
      }
      break;
      
    case STATUS_ERROR:
      if (now - lastBlinkTime >= 300) {
        blinkState = !blinkState;
        if (blinkState) setLights(true, false, false);
        else setLights(false, false, false);
        lastBlinkTime = now;
      }
      break;
      
    default:
      break;
  }
}

// ============ 串口命令处理 ============
void handleSerialCommand() {
  if (Serial.available() <= 0) return;
  
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toLowerCase();
  
  if (cmd.length() == 0) return;

  if (cmd == "thinking") {
    setStatusThinking();
  }
  else if (cmd == "working") {
    setStatusWorking();
  }
  else if (cmd == "waiting") {
    setStatusWaiting();
  }
  else if (cmd == "done") {
    setStatusDone();
  }
  else if (cmd == "idle") {
    setStatusIdle();
  }
  else if (cmd == "error") {
    setStatusError();
  }
  else if (cmd == "status") {
    // 返回当前状态
    Serial.print("STATUS:");
    switch (currentStatus) {
      case STATUS_IDLE:     Serial.println("idle"); break;
      case STATUS_THINKING: Serial.println("thinking"); break;
      case STATUS_WORKING:  Serial.println("working"); break;
      case STATUS_WAITING:  Serial.println("waiting"); break;
      case STATUS_DONE:     Serial.println("done"); break;
      case STATUS_ERROR:    Serial.println("error"); break;
    }
  }
  else if (cmd == "help") {
    Serial.println("=== 可用命令 ===");
    Serial.println("thinking  - 🔴 思考中");
    Serial.println("working   - 🔴🟡 执行中");
    Serial.println("waiting   - 🟡 等待确认");
    Serial.println("done      - 🟢 完成");
    Serial.println("idle      - 🟢 空闲");
    Serial.println("error     - 🔴 出错");
    Serial.println("status    - 查看当前状态");
    Serial.println("help      - 显示本帮助");
  }
  else {
    Serial.print("ERROR:未知命令:");
    Serial.println(cmd);
  }
}

void printWelcome() {
  Serial.println();
  Serial.println("========================================");
  Serial.println("  Claude Code 任务状态指示器");
  Serial.println("  通信方式: USB串口 (无需WiFi)");
  Serial.println("========================================");
  Serial.println("  输入 help 查看可用命令");
  Serial.println("  输入 status 查看当前状态");
  Serial.println("========================================");
  Serial.println();
}

// ============ 初始化 ============
void setup() {
  Serial.begin(115200);
  delay(100);

  pinMode(RED_PIN, OUTPUT);
  pinMode(YELLOW_PIN, OUTPUT);
  pinMode(GREEN_PIN, OUTPUT);
  
  setStatusIdle();
  printWelcome();
}

// ============ 主循环 ============
void loop() {
  handleSerialCommand();
  updateBlink();
}