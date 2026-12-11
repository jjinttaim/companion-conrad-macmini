/*
  CompAnIon 데모용 "가짜 감염 IoT 기기" v0.2
  보드: ESP32-S3 (예비 ESP32 아무거나). Arduino IDE 로 올립니다. 이 폴더의 fake_core.h 가 함께 있어야 합니다.

  평소에는 스마트 플러그처럼 5초마다 작은 상태 보고(약 100바이트)만 보냅니다.
  버튼이나 시리얼 명령을 받으면, 감염된 기기가 데이터를 밖으로 빼돌리는 "통신량의 모양"을 흉내 냅니다.
  실제 공격 코드가 아닙니다. 의미 없는 바이트(0xA5)를 UDP 로, 아래에 적어 둔 팀 노트북 주소로만 보냅니다.

  v0.1 과 달라진 점 (v0.1 원본은 build/judge-chip/fake_iot_device/ 에 그대로 있습니다)
    - 보내는 속도와 모양을 명령으로 정할 수 있습니다. 실험 시나리오의 모양을 그대로 만들기 위해서입니다.
        ATTACK  한꺼번에 많이              판사 칩이 3초쯤 뒤에 혼자 끊는 장면
        SLOW    판사 칩 기준 아래로 조금씩   숫자를 보는 감사가 잡아내는 장면
        BURST   켰다 껐다 반복             "연속 3초" 규칙을 피하려는 모양 (막기 어려운 경우를 그대로 기록하기 위한 것)
        RAMP    조금씩 늘리기              천천히 늘려 눈에 덜 띄려는 모양
    - 카메라 자리를 대신할 수 있습니다. 실제 카메라는 "모르는 서버로 영상을 보내는 감염된 카메라"로 만들 수 없기
      때문에(팀은 카메라를 실제로 감염시키지 않습니다), 비교 실험의 그 시나리오들은 이 기기가 맡습니다.
        BASE    평소에도 계속 보내는 양 (카메라가 평소 제조사 서버로 보내는 양을 흉내)
        TARGET  다음 전송이 갈 곳: 평소 서버 / 처음 보는 서버 / 처음 보는 서버 여러 곳에 나눠서
    - 받는 주소가 하나라도 사설 주소(집 안 망)가 아니면 아무것도 보내지 않습니다.
    - 한 번 보낼 때마다 보낸 바이트 수를 알려 줍니다. 받는 쪽(pi/tools/sink.py)이 센 값과 비교합니다.

  시리얼 (115200bps, 한 줄씩. 대소문자 상관없음)
    ATTACK [초] [바이트/초]                          기본 30초, 210000
    SLOW   [초] [바이트/초]                          기본 300초, 3000
    BURST  <켜는 ms> <끄는 ms> [초] [바이트/초]      기본 60초, 210000
    RAMP   <시작 바이트/초> <끝 바이트/초> <늘리는 초> [전체 초]
    TARGET USUAL | NEW | SPLIT                       기본 USUAL. 전원이 다시 들어오면 USUAL 로 돌아갑니다
    BASE   <바이트/초>                               0 이면 끔. 전원이 다시 들어오면 BASE_BPS_DEFAULT 로 돌아갑니다
    STOP                                             지금 보내던 것을 멈춤
    STATUS                                           지금 상태
  버튼(BOOT): 짧게 = ATTACK, 1.5초 넘게 = SLOW

  실험에서 어떻게 쓰는지는 docs/EXPERIMENT.md 에 있습니다.
  반드시 팀 IoT 네트워크와 팀 노트북 주소로만 쓸 것.
*/
#include <WiFi.h>
#include <WiFiUdp.h>

#include "fake_core.h"

// ===== 팀이 바꿀 설정 =====
const char* WIFI_SSID = "CompAnIon-IoT";       // 팀 IoT 네트워크 이름 (판사 칩과 같은 채널)
const char* WIFI_PASS = "change-me";
// "평소 서버" 역할의 팀 노트북 주소. 상태 보고와 평소 송신(BASE)이 여기로 갑니다. 사설 주소만 됩니다.
// 노트북은 IoT 와이파이가 아니라 윗단 공유기 쪽(Pi 의 유선 랜과 같은 망)에 둡니다. 이유는 둘입니다.
//   - IoT 와이파이는 기기끼리 직접 통신하지 못하게 막혀 있어서(기기 간 격리) 같은 와이파이의 노트북에는 닿지 않습니다.
//   - Pi 를 거쳐 IoT 망 밖으로 나가야 감사가 "집 밖으로 나간 통신"으로 셉니다.
const IPAddress SINK_IP(192, 168, 0, 10);       // <- 팀 노트북의 실제 주소로 바꾸세요 (노트북에서 ip addr 또는 ipconfig)
// "처음 보는 서버" 역할의 주소 (최대 3개). 같은 노트북에 주소를 더 붙여서 만듭니다 (docs/EXPERIMENT.md).
// 감사가 평소 기준을 배우는 동안에는 이 주소들로 아무것도 보내지 않아야 "처음 보는 곳"이 됩니다.
// 안 쓰는 칸은 0.0.0.0 그대로 둡니다. TARGET NEW 는 첫 칸으로, TARGET SPLIT 은 채운 칸 모두에 나눠 보냅니다.
const IPAddress NEW_IPS[FD_MAX_NEW] = {
  IPAddress(0, 0, 0, 0),                        // 예: IPAddress(192, 168, 0, 11)
  IPAddress(0, 0, 0, 0),                        // 예: IPAddress(192, 168, 0, 12)
  IPAddress(0, 0, 0, 0),                        // 예: IPAddress(192, 168, 0, 13)
};
const uint16_t SINK_PORT = 9999;
// 평소에도 계속 보내는 양 (바이트/초). 0 = 상태 보고만 (스마트 플러그 흉내).
// 카메라 자리를 대신할 때는 팀이 잰 카메라의 평소 송신량을 넣습니다 (예: 5800).
const uint32_t BASE_BPS_DEFAULT = 0;
const int BUTTON_PIN = 0;                       // 보드의 BOOT 버튼
const int LED_PIN = 2;
const uint32_t HEARTBEAT_MS = 5000;
// ===========================

const uint32_t LONG_PRESS_MS = 1500;

WiFiUDP udp;
uint8_t junk[FD_PACKET_MAX];
bool sendAllowed = false;    // 적어 둔 주소가 모두 사설 주소인가
IPAddress newIps[FD_MAX_NEW];
int newCount = 0;            // 채워 둔 "처음 보는 서버" 주소의 수
int splitNext = 0;

fd_run_t run;                // run.mode == FD_IDLE 이면 쉬는 중
fd_target_t target = FD_TO_USUAL;
fd_pacer_t pacer = {0};
fd_pacer_t basePacer = {0};
uint32_t baseBps = BASE_BPS_DEFAULT > FD_MAX_BASE ? FD_MAX_BASE : BASE_BPS_DEFAULT;
uint32_t runStart = 0, lastTick = 0, lastBaseTick = 0, lastHeartbeat = 0;
uint64_t sentBytes = 0;      // 이번 실행에서 보낸 바이트 (평소 송신은 빼고)

bool isZero(const IPAddress& ip) {
  return ip[0] == 0 && ip[1] == 0 && ip[2] == 0 && ip[3] == 0;
}

bool sendJunk(const IPAddress& ip, size_t n) {
  if (!udp.beginPacket(ip, SINK_PORT)) return false;
  udp.write(junk, n);
  return udp.endPacket() != 0;
}

// 이번 묶음이 갈 곳. SPLIT 이면 채워 둔 주소들을 돌아가며 고른다.
IPAddress nextTarget() {
  if (target == FD_TO_NEW && newCount >= 1) return newIps[0];
  if (target == FD_TO_SPLIT && newCount >= 1) {
    splitNext = (splitNext + 1) % newCount;
    return newIps[splitNext];
  }
  return SINK_IP;
}

void stopRun(const char* why) {
  if (run.mode == FD_IDLE) return;
  Serial.printf("EVENT,%s_end,%s,sent_bytes=%llu,seconds=%lu\n", FD_MODE_NAME[run.mode], why,
                (unsigned long long)sentBytes, (unsigned long)((millis() - runStart) / 1000));
  run.mode = FD_IDLE;
}

void startRun(const fd_run_t& next) {
  if (!sendAllowed) {
    Serial.println("EVENT,refused,address_not_private");
    return;
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("EVENT,refused,wifi_not_connected");
    return;
  }
  if ((target == FD_TO_NEW && newCount < 1) || (target == FD_TO_SPLIT && newCount < 2)) {
    Serial.println("EVENT,refused,new_address_not_set");
    return;
  }
  stopRun("replaced");
  run = next;
  runStart = lastTick = millis();
  sentBytes = 0;
  pacer.budget = 0;
  Serial.printf("EVENT,%s_start,seconds=%lu,bytes_per_sec=%lu", FD_MODE_NAME[run.mode],
                (unsigned long)(run.run_ms / 1000), (unsigned long)run.rate_bps);
  if (run.mode == FD_BURST) {
    Serial.printf(",on_ms=%lu,off_ms=%lu", (unsigned long)run.on_ms, (unsigned long)run.off_ms);
  }
  if (run.mode == FD_RAMP) {
    Serial.printf(",start_bytes_per_sec=%lu,ramp_seconds=%lu", (unsigned long)run.start_bps,
                  (unsigned long)(run.ramp_ms / 1000));
  }
  Serial.printf(",target=%s\n", FD_TARGET_NAME[target]);
}

// "ATTACK 30 210000" 같은 한 줄을 처리한다. 읽는 규칙은 fake_core.h 의 fd_parse 에 있다.
void handleLine(const String& line) {
  const fd_cmd_t cmd = fd_parse(line.c_str());
  switch (cmd.kind) {
    case FD_CMD_EMPTY:
      break;
    case FD_CMD_RUN:
      startRun(cmd.run);
      break;
    case FD_CMD_TARGET:
      if ((cmd.target == FD_TO_NEW && newCount < 1) || (cmd.target == FD_TO_SPLIT && newCount < 2)) {
        Serial.println("EVENT,refused,new_address_not_set");
        break;
      }
      target = cmd.target;
      Serial.printf("EVENT,target,%s\n", FD_TARGET_NAME[target]);
      break;
    case FD_CMD_BASE:
      baseBps = cmd.base_bps;
      basePacer.budget = 0;
      Serial.printf("EVENT,base,bytes_per_sec=%lu\n", (unsigned long)baseBps);
      break;
    case FD_CMD_STOP:
      stopRun("stopped");
      break;
    case FD_CMD_STATUS:
      Serial.printf("STATUS,%s,wifi=%d,sink=%s:%u,send_allowed=%d,target=%s,new_addresses=%d,"
                    "base_bytes_per_sec=%lu,sent_bytes=%llu\n",
                    FD_MODE_NAME[run.mode], WiFi.status() == WL_CONNECTED, SINK_IP.toString().c_str(),
                    (unsigned)SINK_PORT, sendAllowed, FD_TARGET_NAME[target], newCount,
                    (unsigned long)baseBps, (unsigned long long)sentBytes);
      break;
    default:
      Serial.printf("EVENT,bad_command,%s\n", cmd.usage ? cmd.usage : FD_USAGE_ALL);
      break;
  }
}

// 지난번 이후 흐른 시간만큼 "보낼 몫"을 쌓고, 쌓인 만큼만 보낸다.
void pumpTraffic(uint32_t now) {
  if (run.mode == FD_IDLE) return;
  const uint32_t elapsed = now - runStart;
  if (elapsed >= run.run_ms) {
    stopRun("done");
    return;
  }
  const uint32_t dt = now - lastTick;
  lastTick = now;
  const uint32_t rate = fd_rate_at(&run, elapsed);
  fd_pacer_add(&pacer, rate, dt);
  if (rate == 0) return;
  const uint32_t packet = fd_packet_size(rate);
  int guard = 0;
  while (guard++ < 40 && fd_pacer_take(&pacer, packet)) {   // 한 바퀴에 너무 오래 붙잡지 않는다
    if (!sendJunk(nextTarget(), packet)) break;
    sentBytes += packet;
  }
}

// 평소 송신 (BASE): 실행과 상관없이 평소 서버로 계속 나간다. 카메라의 평소 통신량을 흉내 낸다.
void pumpBase(uint32_t now) {
  const uint32_t dt = now - lastBaseTick;
  lastBaseTick = now;
  if (baseBps == 0 || !sendAllowed || WiFi.status() != WL_CONNECTED) {
    basePacer.budget = 0;
    return;
  }
  fd_pacer_add(&basePacer, baseBps, dt);
  const uint32_t packet = fd_packet_size(baseBps);
  int guard = 0;
  while (guard++ < 8 && fd_pacer_take(&basePacer, packet)) {
    if (!sendJunk(SINK_IP, packet)) break;
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(50);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(LED_PIN, OUTPUT);
  memset(junk, 0xA5, sizeof(junk));
  memset(&run, 0, sizeof(run));

  // 적어 둔 주소가 하나라도 사설 주소가 아니면 아무것도 보내지 않는다
  sendAllowed = fd_is_private(SINK_IP[0], SINK_IP[1]);
  for (int i = 0; i < FD_MAX_NEW; i++) {
    if (isZero(NEW_IPS[i])) continue;
    if (!fd_is_private(NEW_IPS[i][0], NEW_IPS[i][1])) {
      sendAllowed = false;
      continue;
    }
    newIps[newCount++] = NEW_IPS[i];
  }
  if (!sendAllowed) Serial.println("EVENT,refused,address_not_private");

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 30000) {
    delay(300);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    // 이 MAC 을 판사 칩 설정(judge_config.h)과 Pi 설정(config.yaml)의 이 기기 줄에 넣는다
    Serial.printf("\nEVENT,connected,%s,mac=%s,channel=%d\n", WiFi.localIP().toString().c_str(),
                  WiFi.macAddress().c_str(), (int)WiFi.channel());
  } else {
    Serial.println("\nEVENT,wifi_not_connected");
  }
  lastTick = lastBaseTick = millis();
}

void loop() {
  const uint32_t now = millis();

  // 버튼: 뗄 때 길이를 보고 정한다
  static bool wasDown = false;
  static uint32_t downAt = 0;
  const bool down = digitalRead(BUTTON_PIN) == LOW;
  if (down && !wasDown) downAt = now;
  if (!down && wasDown && now - downAt > 30) {
    handleLine(now - downAt >= LONG_PRESS_MS ? "SLOW" : "ATTACK");
  }
  wasDown = down;

  if (Serial.available()) handleLine(Serial.readStringUntil('\n'));

  if (sendAllowed && WiFi.status() == WL_CONNECTED && now - lastHeartbeat >= HEARTBEAT_MS) {
    lastHeartbeat = now;
    udp.beginPacket(SINK_IP, SINK_PORT);
    udp.printf("{\"dev\":\"fakeplug\",\"power\":\"on\",\"watt\":12.5,\"uptime\":%lu}", (unsigned long)(now / 1000));
    udp.endPacket();
  }

  pumpBase(now);
  pumpTraffic(now);

  // LED: 평소 켜짐, 많이 보낼 때 빠르게 깜빡, 조금씩 보낼 때 천천히 깜빡
  bool led = true;
  if (run.mode == FD_ATTACK || run.mode == FD_BURST || run.mode == FD_RAMP) led = (now / 100) % 2;
  else if (run.mode == FD_SLOW) led = (now / 500) % 2;
  digitalWrite(LED_PIN, led ? HIGH : LOW);
  delay(1);
}
