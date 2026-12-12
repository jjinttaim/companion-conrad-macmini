/*
  CompAnIon 판사 칩 v0.4 (Arduino IDE 용)
  보드: ESP32-S3 (ESP32 일반 보드에서도 동작). 1주차 측정 시험은 이 스케치로 합니다.
  잠금(Secure Boot, Flash Encryption)은 Arduino IDE 로는 켤 수 없어서 ../judge_idf 빌드를 씁니다.

  v0.2 와 달라진 점 (v0.2 원본은 build/judge-chip/ 에 그대로 있습니다)
    - 판사의 규칙을 judge_core.c 로 옮겼습니다. 같은 파일이 PC 시뮬레이터와 ESP-IDF 빌드에서도 돌아갑니다.
    - 팀이 바꾸는 설정은 judge_config.h 한 파일에 모았습니다.
    - 끊긴 상태가 재부팅 뒤에도 유지됩니다. 버튼을 눌러야만 풀립니다.
    - 버튼은 지금 묻고 있는 기기만 승인합니다 (설정에서 v0.2 방식으로 되돌릴 수 있음).
    - STAT 줄 끝에 묶음 전송(A-MPDU) 프레임 수, 40MHz 프레임 수, 남의 공유기로 간 프레임 수가 붙습니다.
    - RADIO 줄이 1초마다 나옵니다: 채널, 공유기 비컨 수, 공유기 상태, 채널 훑는 중인지.
    - 기기가 조용해지거나 공유기 신호가 사라지면 다른 채널을 훑어 찾습니다 (채널 바꾸기 공격 대응).

  시리얼 (115200bps, 한 줄씩)
    나가는 줄: HELLO, STAT, RADIO, EVENT (선택: SIG)   자세한 형식은 firmware/README.md
    받는 줄:   CUT <기기> / REQ <기기> / STATUS         그 밖의 줄은 모두 무시 (승인, 복구 명령은 없음)

  주의: 팀 소유 기기의 MAC 만 judge_config.h 에 넣을 것. 남의 기기 통신을 재는 데 쓰지 말 것.
        릴레이로는 저전압(5V USB, 12V DC)만 끊을 것. 220V 는 절대 만지지 않는다.
*/

#include <Preferences.h>
#include <WiFi.h>
#include "esp_wifi.h"

#include "judge_config.h"
#include "judge_core.h"

#if JUDGE_SIGN_EVENTS
#include <SparkFun_ATECCX08a_Arduino_Library.h>
#include <Wire.h>
#endif

static jc_core_t core;
static portMUX_TYPE coreMux = portMUX_INITIALIZER_UNLOCKED;
static Preferences prefs;

static const int RELAY_PINS[] = JUDGE_RELAY_PINS;
static const int DEVICE_LED_PINS[] = JUDGE_DEVICE_LED_PINS;
static const int NUM_RELAYS = sizeof(RELAY_PINS) / sizeof(RELAY_PINS[0]);
static const int NUM_DEVICE_LEDS = sizeof(DEVICE_LED_PINS) / sizeof(DEVICE_LED_PINS[0]);

static jc_led_mode_t ledModes[JC_LED_COUNT];
static char lineBuf[JC_CMD_MAX + 8];
static size_t lineLen = 0;
static bool lineOverflow = false;

// ---------------------------------------------------------------------------
// 보드 역할: 릴레이, LED, 시리얼, 저장소, 채널
// ---------------------------------------------------------------------------

static void relayWrite(int relay, bool powerOn) {
  if (relay < 0 || relay >= NUM_RELAYS || RELAY_PINS[relay] < 0) return;
  const bool level = JUDGE_RELAY_ACTIVE_LOW ? !powerOn : powerOn;
  digitalWrite(RELAY_PINS[relay], level ? HIGH : LOW);
}

static void halRelay(void*, int relay, bool powerOn) { relayWrite(relay, powerOn); }

static void halLed(void*, int led, jc_led_mode_t mode) {
  if (led >= 0 && led < JC_LED_COUNT) ledModes[led] = mode;
}

static void halWriteLine(void*, const char* line) {
  Serial.print(line);
  Serial.print('\n');
}

static void halSetChannel(void*, uint8_t ch) {
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);  // 20MHz 폭으로 고정
}

static bool halPersistLoad(void*, jc_persist_t* out) {
  prefs.begin("judge", true);
  const size_t n = prefs.getBytes("state", out, sizeof(*out));
  prefs.end();
  return n == sizeof(*out);
}

static void halPersistSave(void*, const jc_persist_t* in) {
  prefs.begin("judge", false);
  prefs.putBytes("state", in, sizeof(*in));
  prefs.end();
}

// 버튼으로 등록한 기기 목록 (v0.4)
static bool halTableLoad(void*, jc_table_t* out) {
  prefs.begin("judge", true);
  const size_t n = prefs.getBytes("table", out, sizeof(*out));
  prefs.end();
  return n == sizeof(*out);
}

static bool halTableSave(void*, const jc_table_t* in) {
  prefs.begin("judge", false);
  const size_t n = prefs.putBytes("table", in, sizeof(*in));
  prefs.end();
  return n == sizeof(*in);
}

static void halLock(void*) { portENTER_CRITICAL(&coreMux); }
static void halUnlock(void*) { portEXIT_CRITICAL(&coreMux); }

static int ledPin(int led) {
  if (led == JC_LED_BUTTON) return JUDGE_BUTTON_LED_PIN;
  if (led == JC_LED_ALERT) return JUDGE_ALERT_LED_PIN;
  if (led - 2 < NUM_DEVICE_LEDS) return DEVICE_LED_PINS[led - 2];
  return -1;
}

static void refreshLeds(uint32_t t) {
  for (int i = 0; i < JC_LED_COUNT; i++) {
    const int pin = ledPin(i);
    if (pin < 0) continue;
    bool on = false;
    if (ledModes[i] == JC_LED_ON) on = true;
    else if (ledModes[i] == JC_LED_SLOW) on = (t / 500) % 2;  // 느리게 깜빡임: 승인 대기
    else if (ledModes[i] == JC_LED_FAST) on = (t / 150) % 2;  // 빠르게 깜빡임: 차단됨
    digitalWrite(pin, on ? HIGH : LOW);
  }
}

// ---------------------------------------------------------------------------
// 사건 기록 서명 (선택, ATECC608). judge_config.h 의 JUDGE_SIGN_EVENTS 가 1 일 때만
// ---------------------------------------------------------------------------
#if JUDGE_SIGN_EVENTS
// 라이브러리가 디버그 글자를 시리얼에 찍지 않도록 버리는 통로
class NullStream : public Stream {
 public:
  int available() override { return 0; }
  int read() override { return -1; }
  int peek() override { return -1; }
  void flush() override {}
  size_t write(uint8_t) override { return 1; }
};
static NullStream nullStream;
static ATECCX08A atecc;

static bool halSign(void*, const uint8_t digest[32], uint8_t sig[64]) {
  uint8_t data[32];
  memcpy(data, digest, 32);
  if (!atecc.createSignature(data)) return false;  // 0번 칸의 개인키로 서명. 키는 칩 밖으로 안 나온다
  memcpy(sig, atecc.signature, 64);
  return true;
}

// 보안칩이 준비돼 있으면 공개키를 "PUBKEY,<hex>" 로 알리고 true
static bool signInit() {
  Wire.begin();
  if (!atecc.begin(ATECC508A_ADDRESS_DEFAULT, Wire, nullStream)) return false;
  atecc.readConfigZone(false);
  // 설정과 키가 잠겨 있어야 서명할 수 있다 (SparkFun 예제 Example1_Configuration 으로 한 번 준비)
  if (!atecc.configLockStatus || !atecc.dataOTPLockStatus || !atecc.slot0LockStatus) return false;
  if (!atecc.generatePublicKey(0, false)) return false;
  static const char HEX_DIGITS[] = "0123456789abcdef";
  char line[8 + 130];
  memcpy(line, "PUBKEY,", 7);
  for (int i = 0; i < 64; i++) {
    line[7 + 2 * i] = HEX_DIGITS[atecc.publicKey64Bytes[i] >> 4];
    line[8 + 2 * i] = HEX_DIGITS[atecc.publicKey64Bytes[i] & 0x0F];
  }
  line[7 + 128] = '\0';
  halWriteLine(nullptr, line);
  return true;
}
#endif

// ---------------------------------------------------------------------------
// 와이파이 엿듣기. 와이파이 작업 안에서 불리므로 짧게 끝낸다
// ---------------------------------------------------------------------------
static void snifferCallback(void* buf, wifi_promiscuous_pkt_type_t type) {
  if (type != WIFI_PKT_DATA && type != WIFI_PKT_MGMT) return;
  const wifi_promiscuous_pkt_t* pkt = (const wifi_promiscuous_pkt_t*)buf;
  if (pkt->rx_ctrl.rx_state != 0) return;       // 수신 오류가 난 프레임
  const uint16_t sigLen = pkt->rx_ctrl.sig_len;  // FCS 4바이트 포함
  uint16_t cap = sigLen >= 4 ? sigLen - 4 : 0;
  // 데이터 프레임은 헤더만, 비컨은 채널 정보가 든 앞부분만 읽는다
  if (type == WIFI_PKT_DATA) {
    if (cap > 32) cap = 32;
  } else if (cap > 512) {
    cap = 512;
  }
  jc_on_raw_frame(&core, pkt->payload, cap, sigLen, (int8_t)pkt->rx_ctrl.rssi,
                  pkt->rx_ctrl.aggregation != 0, pkt->rx_ctrl.cwb != 0, (uint8_t)pkt->rx_ctrl.channel);
}

static void startSniffer() {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();  // 판사 칩은 어떤 와이파이에도 접속하지 않는다. 듣기만 한다
  // 한국에서 쓰는 2.4GHz 채널 1~13 을 모두 들을 수 있게 한다
  wifi_country_t country = {};
  country.cc[0] = 'K'; country.cc[1] = 'R'; country.cc[2] = 0;
  country.schan = 1;
  country.nchan = 13;
  country.policy = WIFI_COUNTRY_POLICY_MANUAL;
  esp_wifi_set_country(&country);
  wifi_promiscuous_filter_t filter = {};
  filter.filter_mask = WIFI_PROMIS_FILTER_MASK_DATA | WIFI_PROMIS_FILTER_MASK_DATA_MPDU |
                       WIFI_PROMIS_FILTER_MASK_DATA_AMPDU | WIFI_PROMIS_FILTER_MASK_MGMT;
  esp_wifi_set_promiscuous_filter(&filter);
  esp_wifi_set_promiscuous_rx_cb(&snifferCallback);
  esp_wifi_set_promiscuous(true);
}

// ---------------------------------------------------------------------------
// Pi 에서 오는 줄
// ---------------------------------------------------------------------------
static void pollSerial() {
  while (Serial.available() > 0) {
    const char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (lineOverflow) {
        jc_on_serial_line(&core, "?too_long", millis());  // ignored_command 로 기록된다
      } else if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        jc_on_serial_line(&core, lineBuf, millis());
      }
      lineLen = 0;
      lineOverflow = false;
    } else if (lineLen + 1 < sizeof(lineBuf)) {
      lineBuf[lineLen++] = ch;
    } else {
      lineOverflow = true;
    }
  }
}

// ---------------------------------------------------------------------------
void setup() {
  // 가장 먼저: 릴레이를 "꺼짐(전원 차단)" 값으로 붙잡는다. 켜는 것은 jc_init 이 한다.
  // 값을 먼저 쓰고 출력으로 바꿔야 부팅 순간에 기기 전원이 잠깐 들어오지 않는다.
  for (int i = 0; i < NUM_RELAYS; i++) {
    if (RELAY_PINS[i] < 0) continue;
    relayWrite(i, false);
    pinMode(RELAY_PINS[i], OUTPUT);
    relayWrite(i, false);
  }
  for (int i = 0; i < JC_LED_COUNT; i++) {
    if (ledPin(i) >= 0) pinMode(ledPin(i), OUTPUT);
  }
  pinMode(JUDGE_BUTTON_PIN, INPUT_PULLUP);

  Serial.begin(115200);
  startSniffer();

  jc_config_t cfg;
  judge_fill_config(&cfg);

  jc_hal_t hal = {};
  hal.relay_set = halRelay;
  hal.led_mode = halLed;
  hal.write_line = halWriteLine;
  hal.set_channel = halSetChannel;
  hal.persist_load = halPersistLoad;
  hal.persist_save = halPersistSave;
  hal.table_load = halTableLoad;
  hal.table_save = halTableSave;
  hal.lock = halLock;
  hal.unlock = halUnlock;
#if JUDGE_SIGN_EVENTS
  if (signInit()) {
    hal.sign = halSign;
  } else {
    cfg.sign_events = false;
    halWriteLine(nullptr, "EVENT,0,-,sign_chip_not_ready");
  }
#endif

  const int rc = jc_init(&core, &cfg, JUDGE_DEVICES, (uint8_t)JUDGE_NUM_DEVICES, &hal, millis());
  if (rc != JC_OK) {
    // 설정이 잘못됐다 (이름, MAC, 릴레이 중복 등). 릴레이는 모두 꺼 둔 채로 멈추고 이유를 알린다.
    for (;;) {
      Serial.printf("EVENT,%lu,-,config_error_%d\n", (unsigned long)millis(), rc);
      if (JUDGE_BUTTON_LED_PIN >= 0) digitalWrite(JUDGE_BUTTON_LED_PIN, (millis() / 100) % 2);
      delay(2000);
    }
  }
}

void loop() {
  const uint32_t t = millis();
  pollSerial();
  jc_on_button_level(&core, digitalRead(JUDGE_BUTTON_PIN) == LOW, t);
  jc_tick(&core, t);
  refreshLeds(t);
  delay(5);
}
