/*
  CompAnIon 판사 칩 설정. 팀이 고치는 값은 전부 이 파일에 있습니다.
  Arduino 스케치(judge_sniffer_v3)와 ESP-IDF 빌드(judge_idf)가 같은 파일을 씁니다.
  (Arduino 스케치 폴더에는 복사본이 들어 있습니다. 고친 뒤 tools/sync_core.py 를 한 번 돌리세요.)

  주의: 팀 소유 기기의 MAC 만 넣을 것. 남의 기기 통신을 재는 데 쓰지 말 것.
*/
#ifndef JUDGE_CONFIG_H
#define JUDGE_CONFIG_H

#include "judge_core.h"

/* ---------- 1. IoT 망 ---------- */
/* IoT 전용 와이파이(Pi 핫스팟)의 채널. 핫스팟 설정에서 숫자로 고정해 둔 값과 같아야 한다 */
#define JUDGE_WIFI_CHANNEL 6

/* 공유기(핫스팟) 감시. 1 로 바꾸고 BSSID 에 Pi 의 wlan0 MAC 을 넣는다 (Pi 에서 `ip link show wlan0`).
   켜 두면 공유기 신호가 사라지거나 채널을 옮겼을 때, 기기가 남의 공유기에 붙었을 때를 알아챈다.
   BSSID 는 감시를 꺼 두어도 버튼 등록(5번)이 "우리 와이파이에 붙은 기기"를 이웃집 기기와 가르는 데 쓴다.
   비워 두면 아래 목록 기기들이 보내는 곳에서 배운다 (목록 기기가 하나도 안 켜져 있으면 등록이 거절된다) */
#define JUDGE_AP_WATCH 0
#define JUDGE_AP_BSSID {0x00, 0x00, 0x00, 0x00, 0x00, 0x00}

/* ---------- 2. 지키는 기기 목록 (최대 8개) ---------- */
/* 이름: 소문자, 숫자, 밑줄만. Pi 의 config.yaml 에 적는 이름과 같아야 한다.
   MAC: 기기 앱, 공유기 접속 목록, 또는 Pi 에서 `ip neigh` 로 확인.
   릴레이: 4채널 릴레이의 몇 번째 칸인지(0~3). 전원을 끊을 수 없는 기기(220V 플러그, 전구)는 -1.
   기준(B/s)과 연속 초: README 의 "기준값 정하기"대로 기기마다 재서 정한다. 아래 숫자는 임시값.
   침묵 초: 이 시간 동안 한 프레임도 안 보이면 "조용해짐". 1주차에 대기 중 프레임 간격을 잰 뒤
           그 최댓값의 3배 이상으로 정한다. 0 이면 이 기기는 침묵 규칙을 쓰지 않는다. */
static const jc_device_cfg_t JUDGE_DEVICES[] = {
    /* 이름        종류         MAC                                     릴레이  기준    연속  침묵 */
    {"living",   "camera",    {0x00, 0x00, 0x00, 0x00, 0x00, 0x01},   0,     50000,  3,    0},
    {"fakeplug", "fake_plug", {0x00, 0x00, 0x00, 0x00, 0x00, 0x02},   1,     5000,   3,    0}, /* 가짜 감염 IoT 기기 */
    /* {"door",   "camera",    {0x00, 0x00, 0x00, 0x00, 0x00, 0x03},   2,     50000,  3,    0}, */
    /* {"desk_plug", "plug",   {0x00, 0x00, 0x00, 0x00, 0x00, 0x04},   -1,    20000,  3,    0}, */
};
#define JUDGE_NUM_DEVICES (sizeof(JUDGE_DEVICES) / sizeof(JUDGE_DEVICES[0]))

/* ---------- 3. 핀 ---------- */
/* 릴레이 칸 0~3 이 연결된 GPIO. v0.2 와 같은 핀이다 (5, 6, 7, 15). 안 쓰는 칸은 -1.
   판사 상자의 출력 잭 1~4 = 칸 0~3 (1, 3 은 9V 길, 2, 4 는 5V 길). 위 목록이 쓰지 않는 칸은
   "빈 칸"이라 평소 꺼져 있고, 버튼으로 새 기기를 등록할 때만 잠깐 켠다 */
#define JUDGE_RELAY_PINS {5, 6, 7, 15}
#define JUDGE_RELAY_ACTIVE_LOW 1      /* 대부분의 릴레이 모듈은 LOW 에서 켜짐. 반대면 0 */
#define JUDGE_BUTTON_PIN 0            /* 승인 버튼 (다른 쪽은 GND). 0번은 보드의 BOOT 버튼 */
#define JUDGE_BUTTON_LED_PIN 2        /* 승인 버튼 LED (330Ω 저항을 거쳐서) */
#define JUDGE_ALERT_LED_PIN -1        /* 경고 LED (공유기 사라짐, 기기 조용해짐, 채널 바뀜). 없으면 -1 */
/* 기기별 LED: 판사 칩이 "어느 기기를 묻는지"를 직접 보여 준다. 기기 목록 순서대로. 없으면 -1 */
#define JUDGE_DEVICE_LED_PINS {-1, -1, -1, -1, -1, -1, -1, -1}

/* ---------- 4. 규칙 ---------- */
#define JUDGE_GUARD_ENABLED 0         /* 0 = 측정과 기록만(학습 모드, 1주차), 1 = 실제로 차단 */
#define JUDGE_APPROVE_SEC 300         /* 버튼 승인이 유지되는 시간 */
#define JUDGE_REQUEST_TIMEOUT_SEC 30  /* Pi 의 승인 요청을 기다리는 시간 */

/* 버튼 한 번의 범위. JC_SCOPE_SCOPED = 지금 묻고 있는 기기만 (끊긴 기기들 또는 요청 중인 하나).
   JC_SCOPE_ALL = v0.2 처럼 모든 기기를 한꺼번에 승인 */
#define JUDGE_APPROVE_SCOPE JC_SCOPE_SCOPED

/* 조용해진 기기: JC_SILENCE_OFF(안 봄), JC_SILENCE_ALERT(알리기만), JC_SILENCE_CUT(못 찾으면 차단) */
#define JUDGE_SILENCE_POLICY JC_SILENCE_ALERT

/* 채널이 바뀌었을 때: JC_MOVE_FOLLOW(따라가서 계속 잼, 자주 바뀌면 차단), JC_MOVE_CUT(바로 차단) */
#define JUDGE_MOVE_POLICY JC_MOVE_FOLLOW
#define JUDGE_HUNT_ENABLED 1          /* 조용해지거나 공유기가 사라지면 다른 채널을 훑어 찾을지 */

/* 저장된 상태가 없으면(처음 켰거나 저장소가 지워졌으면) 모두 끊은 채로 시작해 버튼을 기다린다.
   잠근(Secure Boot) 데모 보드에서는 1 을 권장한다 */
#define JUDGE_FAIL_CLOSED_ON_BLANK 0

/* 사건 기록 서명. 0 = 끔.  Arduino: 1 = ATECC608 (SparkFun ATECCX08a 라이브러리 필요)
                           ESP-IDF: menuconfig 의 "CompAnIon judge" 메뉴에서 켠다 */
#define JUDGE_SIGN_EVENTS 0

/* ---------- 5. 버튼으로 새 기기 등록 (v0.4) ---------- */
/* 1 = 버튼 5초 누르고 떼기 → 새 기기 등록, 10초 → 지금 없는 등록 기기 빼기 (둘 다 짧게 한 번 더 눌러 확인).
   등록한 기기는 칩 안 저장소(NVS)에 남고, 위 2번 목록 뒤에 붙는다 (합쳐서 최대 8개).
   Pi 가 보내는 명령은 그대로 CUT, REQ, STATUS 뿐이라 Pi 는 목록을 바꿀 수 없다 */
#define JUDGE_ENROLL_ENABLED 1
#define JUDGE_ENROLL_BPS 50000        /* 새로 등록한 기기의 처음 기준 (B/s). 배우기가 끝나면 낮아질 수만 있다 */
#define JUDGE_ENROLL_SUSTAIN_SEC 3
#define JUDGE_ENROLL_LEARN_SEC 86400  /* 등록 뒤 이 시간 동안 평소 송신량을 재서 기준을 낮춘다 (하루). 0 = 안 배움 */
#define JUDGE_ENROLL_SCAN_SEC 300     /* 버튼을 뗀 뒤 새 기기가 켜지기를 기다리는 최대 시간 */

/* 위 값으로 jc_config_t 를 채운다 */
static inline void judge_fill_config(jc_config_t *cfg) {
  static const uint8_t bssid[6] = JUDGE_AP_BSSID;
  static const int relay_pins[] = JUDGE_RELAY_PINS;
  int i;
  jc_config_defaults(cfg);
  cfg->home_channel = JUDGE_WIFI_CHANNEL;
  cfg->guard_enabled = JUDGE_GUARD_ENABLED != 0;
  cfg->approve_sec = JUDGE_APPROVE_SEC;
  cfg->request_timeout_sec = JUDGE_REQUEST_TIMEOUT_SEC;
  cfg->approve_scope = JUDGE_APPROVE_SCOPE;
  cfg->ap_watch = JUDGE_AP_WATCH != 0;
  for (i = 0; i < 6; i++) cfg->ap_bssid[i] = bssid[i];
  cfg->silence_policy = JUDGE_SILENCE_POLICY;
  cfg->move_policy = JUDGE_MOVE_POLICY;
  cfg->hunt_enabled = JUDGE_HUNT_ENABLED != 0;
  cfg->fail_closed_on_blank = JUDGE_FAIL_CLOSED_ON_BLANK != 0;
  cfg->sign_events = JUDGE_SIGN_EVENTS != 0;
  cfg->enroll_enabled = JUDGE_ENROLL_ENABLED != 0;
  cfg->enroll_thresh_bps = JUDGE_ENROLL_BPS;
  cfg->enroll_sustain_sec = JUDGE_ENROLL_SUSTAIN_SEC;
  cfg->enroll_learn_sec = JUDGE_ENROLL_LEARN_SEC;
  cfg->enroll_scan_sec = JUDGE_ENROLL_SCAN_SEC;
  cfg->relay_mask = 0; /* 핀이 정해진 칸만 "빈 칸"으로 쓸 수 있다 */
  for (i = 0; i < (int)(sizeof relay_pins / sizeof relay_pins[0]) && i < JC_RELAY_MAX; i++) {
    if (relay_pins[i] >= 0) cfg->relay_mask = (uint8_t)(cfg->relay_mask | (1u << i));
  }
}

#endif /* JUDGE_CONFIG_H */
