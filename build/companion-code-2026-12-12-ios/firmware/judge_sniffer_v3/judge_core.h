/*
  CompAnIon 판사 칩 핵심 로직 (judge_core) v0.3

  이 파일과 judge_core.c 에는 "판사의 규칙"만 들어 있습니다. 보드에 따라 달라지는
  부분(와이파이 수신, 릴레이 핀, LED, 시리얼, 저장소)은 jc_hal_t 라는 함수 묶음으로
  바깥에서 넣어 줍니다. 그래서 같은 코드가 세 곳에서 그대로 돕니다.

    1. Arduino IDE 스케치        (judge_sniffer_v3/)   1주차 측정 시험용
    2. ESP-IDF 프로젝트          (judge_idf/)          Secure Boot, Flash Encryption 잠금용
    3. PC 시뮬레이터와 단위 테스트 (host/)               보드 없이 규칙을 검증

  규칙 요약
    - 목록에 있는 기기(MAC)가 공중으로 내보내는 데이터 프레임의 길이를 1초마다 더한다.
    - 승인 없이 기준(thresh_bps)을 sustain_sec 초 연속으로 넘으면 릴레이로 전원을 끊는다.
    - Pi 는 "CUT <기기>", "REQ <기기>", "STATUS" 만 보낼 수 있다. 승인과 복구는 버튼뿐이다.
    - 끊긴 상태는 저장소에 남아서, 칩이 재부팅돼도 버튼을 누르기 전에는 풀리지 않는다.
    - 기기가 조용해지거나 공유기 신호(비컨)가 사라지면 다른 채널을 훑어 찾는다.
      (장악된 Pi 가 채널을 바꿔 판사의 귀를 막는 공격에 대한 대응)

  C99, 동적 메모리 없음.
*/
#ifndef JUDGE_CORE_H
#define JUDGE_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* 시뮬레이터처럼 보드가 아닌 곳에서 빌드할 때는 꼬리표를 붙여, 화면과 기록에서 진짜 보드와 구분되게 한다
   (firmware/host/Makefile 이 -DJC_FW_SUFFIX="-sim" 을 준다). 보드용 빌드에서는 빈 문자열이다. */
#ifndef JC_FW_SUFFIX
#define JC_FW_SUFFIX ""
#endif
#define JC_FW_VERSION "0.3.0" JC_FW_SUFFIX
#define JC_MAX_DEVICES 8
#define JC_NAME_MAX 16          /* 이름 길이 한도 (끝의 0 포함) */
#define JC_LINE_MAX 200         /* 시리얼 한 줄 최대 길이 */
#define JC_CMD_MAX 48           /* Pi 가 보내는 한 줄 최대 길이 */
#define JC_CH_MIN 1
#define JC_CH_MAX 13            /* 한국 2.4GHz 채널 1~13 */

/* LED 번호: 0 = 승인 버튼 LED, 1 = 경고 LED, 2 + i = i번째 기기 LED */
#define JC_LED_BUTTON 0
#define JC_LED_ALERT 1
#define JC_LED_DEVICE(i) (2 + (i))
#define JC_LED_COUNT (2 + JC_MAX_DEVICES)

typedef enum { JC_ST_NORMAL = 0, JC_ST_APPROVED = 1, JC_ST_CUT = 2 } jc_state_t;
typedef enum { JC_LED_OFF = 0, JC_LED_ON = 1, JC_LED_SLOW = 2, JC_LED_FAST = 3 } jc_led_mode_t;

/* 조용해진 기기를 어떻게 다룰지 */
typedef enum {
  JC_SILENCE_OFF = 0,    /* 침묵 규칙을 쓰지 않음 */
  JC_SILENCE_ALERT = 1,  /* 알리기만 함 (기본) */
  JC_SILENCE_CUT = 2     /* 어느 채널에서도 못 찾으면 전원 차단 (5GHz 도 되는 기기에 권장) */
} jc_silence_policy_t;

/* IoT 망이 약속한 채널을 떠났을 때 */
typedef enum {
  JC_MOVE_FOLLOW = 0,    /* 새 채널로 따라가서 계속 잰다. 너무 자주 옮기면 차단 (기본) */
  JC_MOVE_CUT = 1        /* 채널이 바뀌면 바로 차단하고 버튼을 기다린다 */
} jc_move_policy_t;

/* 버튼 한 번이 무엇을 승인하는지 */
typedef enum {
  JC_SCOPE_SCOPED = 0,   /* 지금 묻고 있는 기기만 (끊긴 기기들, 또는 요청 중인 기기 하나) */
  JC_SCOPE_ALL = 1       /* v0.2 방식: 모든 기기를 한꺼번에 승인 */
} jc_scope_t;

/* 기기 목록의 한 줄. 팀 소유 기기만 넣을 것 */
typedef struct {
  const char *name;      /* 시리얼과 Pi 에서 부르는 이름. 소문자, 숫자, 밑줄, 15자 이하 */
  const char *kind;      /* camera, plug, light, sensor, fake_plug 등 (기록용) */
  uint8_t mac[6];
  int8_t relay;          /* 릴레이 채널 0~3. 전원을 끊을 수 없는 기기(220V 등)는 -1 */
  uint32_t thresh_bps;   /* 1초 송신량(바이트)이 이 값을 넘으면 대량 송신 */
  uint8_t sustain_sec;   /* 몇 초 연속이면 차단할지 */
  uint16_t silent_sec;   /* 이 시간 동안 한 프레임도 없으면 "조용해짐". 0 이면 이 기기는 안 봄 */
} jc_device_cfg_t;

typedef struct {
  uint8_t home_channel;           /* IoT 망 채널 (1~13). 공유기에서 숫자로 고정해 둘 것 */
  bool guard_enabled;             /* false = 측정과 기록만(학습 모드), true = 실제 차단 */
  uint16_t approve_sec;           /* 버튼 승인이 유지되는 시간 */
  uint16_t request_timeout_sec;   /* Pi 의 승인 요청을 기다리는 시간 */
  jc_scope_t approve_scope;
  uint8_t req_limit;              /* 기기 하나가 req_window_sec 안에 받을 수 있는 REQ 수. 0 = 제한 없음 */
  uint16_t req_window_sec;

  bool ap_watch;                  /* 공유기(핫스팟) 비컨 감시 */
  uint8_t ap_bssid[6];            /* IoT 망 공유기의 MAC (Pi 핫스팟이면 Pi 의 wlan0 MAC) */
  uint8_t ap_lost_sec;            /* 비컨이 이 시간(초) 동안 없으면 "공유기 신호 사라짐" */

  jc_silence_policy_t silence_policy;
  uint16_t boot_grace_sec;        /* 전원을 넣은 뒤 기기가 다시 붙을 때까지 봐주는 시간 */

  bool hunt_enabled;              /* 조용해지거나 공유기가 사라지면 다른 채널을 훑을지 */
  uint16_t hunt_dwell_ms;         /* 다른 채널 하나에 머무는 시간 */
  uint16_t hunt_home_ms;          /* 훑는 사이사이 원래 채널로 돌아와 재는 시간 */
  uint8_t hunt_max_sweeps;        /* 이만큼 훑어도 없으면 그만둠 */
  uint16_t hunt_cooldown_sec;     /* 그만둔 뒤 다시 훑기까지 쉬는 시간 */
  jc_move_policy_t move_policy;
  uint8_t max_moves;              /* move_window_sec 안에 이보다 많이 채널이 바뀌면 차단 */
  uint16_t move_window_sec;

  bool latch_cut;                 /* 끊긴 상태를 저장해 재부팅 뒤에도 유지 */
  bool fail_closed_on_blank;      /* 저장된 상태가 없으면 모두 끊은 채로 시작 (저장소를 지우는 공격 대비) */
  bool sign_events;               /* EVENT 줄마다 서명(SIG 줄)을 붙일지. hal.sign 이 있어야 함 */
} jc_config_t;

/* 재부팅 뒤에도 남는 값 */
typedef struct {
  uint32_t magic;
  uint32_t table_hash;   /* 기기 목록이 바뀌면 옛 cut_mask 를 버리기 위한 값 */
  uint32_t cut_mask;     /* 비트 i = i번째 기기가 끊긴 상태 */
  uint32_t boot_count;
} jc_persist_t;
#define JC_PERSIST_MAGIC 0x4A433033u /* "JC03" */

/* 보드마다 다른 부분. 쓰지 않는 함수는 NULL 로 둬도 된다 */
typedef struct {
  void *ctx;
  void (*relay_set)(void *ctx, int relay, bool power_on);
  void (*led_mode)(void *ctx, int led, jc_led_mode_t mode);
  void (*write_line)(void *ctx, const char *line);            /* 줄바꿈 없이 한 줄 */
  void (*set_channel)(void *ctx, uint8_t channel);
  bool (*persist_load)(void *ctx, jc_persist_t *out);
  void (*persist_save)(void *ctx, const jc_persist_t *in);
  bool (*sign)(void *ctx, const uint8_t digest[32], uint8_t sig[64]); /* ECDSA P-256, r||s */
  void (*lock)(void *ctx);     /* 와이파이 콜백과 주 루프가 같은 값을 건드릴 때의 잠금 */
  void (*unlock)(void *ctx);
} jc_hal_t;

/* ---- 아래는 내부 상태. 바깥에서는 읽기만 할 것 ---- */

typedef struct {
  jc_state_t state;
  /* 와이파이 콜백이 더하고, 1초마다 주 루프가 가져가는 값 */
  volatile uint32_t acc_bytes, acc_frames, acc_ampdu, acc_wide, acc_foreign;
  volatile int32_t acc_rssi;
  /* 마지막 1초의 판정 결과 (STAT 줄과 같음) */
  uint32_t last_bps, last_frames;
  uint8_t over_count;
  uint8_t foreign_count;
  uint32_t approved_until_ms;
  uint32_t last_seen_ms;
  uint32_t grace_until_ms;
  uint32_t cut_at_ms;
  uint32_t req_window_start_ms;
  uint8_t req_count;
  bool ever_seen, never_seen_reported;
  bool silent, hunt_done;
  bool foreign_reported, relay_fault_reported;
} jc_dev_rt_t;

typedef enum { JC_HUNT_IDLE = 0, JC_HUNT_AWAY = 1, JC_HUNT_HOME = 2 } jc_hunt_phase_t;

typedef struct {
  jc_hunt_phase_t phase;
  uint8_t next_ch;               /* 다음에 볼 채널 */
  uint8_t visited;               /* 이번 바퀴에서 본 채널 수 */
  uint8_t sweeps;                /* 이번 훑기에서 돈 바퀴 수 */
  uint8_t hint_ch;               /* 공유기가 예고한(CSA) 채널이나 옆 채널에서 샌 비컨의 채널 */
  uint8_t fail_streak;           /* 연달아 못 찾은 횟수 (쉬는 시간을 늘리는 데 씀) */
  uint32_t phase_until_ms;
  uint32_t cooldown_until_ms;
  bool cooldown_set;
  /* 다른 채널 하나에 머무는 동안 와이파이 콜백이 세는 값 */
  volatile uint16_t dev_frames[JC_MAX_DEVICES];
  volatile uint16_t dev_foreign[JC_MAX_DEVICES];
  volatile uint16_t home_bssid_frames;
  volatile uint16_t ap_beacons;
  /* 한 바퀴 도는 동안 가장 많이 보인 채널 */
  uint16_t best_home_frames, best_dev_frames;
  uint8_t best_home_ch, best_dev_ch;
  uint16_t best_foreign[JC_MAX_DEVICES];
  uint8_t best_foreign_ch[JC_MAX_DEVICES];
} jc_hunt_t;

typedef struct jc_core {
  jc_config_t cfg;
  const jc_device_cfg_t *dev;
  uint8_t n;
  jc_hal_t hal;
  jc_dev_rt_t rt[JC_MAX_DEVICES];

  uint32_t now_ms, sec_start_ms, last_tick_ms;
  bool started;

  /* 전파 */
  uint8_t home_ch;               /* 지금 재고 있는 "집" 채널 (따라가기로 바뀔 수 있음) */
  uint8_t radio_ch;              /* 라디오가 지금 맞춰진 채널 */
  uint32_t settle_until_ms;      /* 채널을 바꾼 직후 잠깐은 받은 프레임을 버린다 */
  uint32_t home_ms_acc;          /* 이번 1초 중 집 채널을 들은 시간 */
  volatile uint32_t acc_beacons;
  volatile uint8_t seen_csa_ch, seen_leak_ch;
  uint32_t last_beacons;
  uint8_t ap_miss_sec;
  bool ap_lost, ap_ever_seen;
  uint8_t move_count;
  uint32_t move_window_start_ms, moved_at_ms;
  bool moved_recently;
  jc_hunt_t hunt;

  /* 승인 요청 */
  int8_t pending;
  uint32_t pending_since_ms;

  /* 버튼 (디바운스) */
  bool btn_raw, btn_stable, btn_long_fired;
  uint32_t btn_change_ms, btn_down_ms;

  /* 저장되는 값, 서명 사슬 */
  jc_persist_t persist;
  uint32_t table_hash;
  uint8_t chain[32];
  uint32_t seq;

  uint8_t ignored_this_sec;
  jc_led_mode_t led[JC_LED_COUNT];
  bool led_valid;
} jc_core_t;

/* 기본 설정값을 채운다. 그다음 필요한 것만 고친다 */
void jc_config_defaults(jc_config_t *cfg);

/* 오류 코드 */
#define JC_OK 0
#define JC_ERR_TOO_MANY -1
#define JC_ERR_BAD_NAME -2
#define JC_ERR_BAD_CHANNEL -3
#define JC_ERR_DUP -4
#define JC_ERR_BAD_VALUE -5

/* 설정과 기기 목록을 검사하고 시작한다. 실패하면 음수 (그때 보드는 릴레이를 모두 끈 채 멈출 것).
   devices 는 프로그램이 끝날 때까지 살아 있어야 한다. */
int jc_init(jc_core_t *c, const jc_config_t *cfg, const jc_device_cfg_t *devices, uint8_t n,
            const jc_hal_t *hal, uint32_t now_ms);

/* 주 루프에서 5~20ms 마다 부른다 */
void jc_tick(jc_core_t *c, uint32_t now_ms);

/* 받은 802.11 프레임 하나. 와이파이 콜백에서 부른다. 짧게 끝난다.
   frame: 헤더부터 시작하는 바이트, cap_len: frame 에서 읽어도 되는 길이,
   sig_len: 공중에서의 전체 길이(FCS 포함), rx_channel: 수신 채널(모르면 0),
   aggregated: 묶음 전송(A-MPDU) 여부, wide40: 40MHz 프레임 여부 */
void jc_on_raw_frame(jc_core_t *c, const uint8_t *frame, uint16_t cap_len, uint16_t sig_len,
                     int8_t rssi, bool aggregated, bool wide40, uint8_t rx_channel);

/* 버튼 핀의 현재 값(눌림 = true). 주 루프에서 jc_tick 직전에 매번 부른다 */
void jc_on_button_level(jc_core_t *c, bool pressed, uint32_t now_ms);

/* Pi 가 보낸 한 줄 (줄바꿈 제외) */
void jc_on_serial_line(jc_core_t *c, const char *line, uint32_t now_ms);

/* 읽기용 도우미 */
const char *jc_state_name(jc_state_t s);
int jc_find_device(const jc_core_t *c, const char *name);

/* 테스트가 버튼 동작을 직접 부를 때 쓴다 (보드에서는 jc_on_button_level 이 대신 부른다) */
void jc_button_short(jc_core_t *c);
void jc_button_long(jc_core_t *c);

#ifdef __cplusplus
}
#endif
#endif /* JUDGE_CORE_H */
