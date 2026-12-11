/*
  판사 칩 핵심 로직 단위 테스트 (PC 에서 실행, 보드 필요 없음).
  실행:  make -C firmware/host test
  메모리 오류 검사(ASan, UBSan)를 켜고 돌린다. 장면 단위 시험은 pi/tests/test_judge_sim.py 에 있다.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jc_sha256.h"
#include "judge_core.h"

static int failures, checks;
#define CHECK(cond)                                                              \
  do {                                                                           \
    checks++;                                                                    \
    if (!(cond)) {                                                               \
      failures++;                                                                \
      printf("  FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);                   \
    }                                                                            \
  } while (0)

/* ---------------- 기록하는 가짜 보드 ---------------- */

#define LOG_MAX 4096
static char logbuf[LOG_MAX][JC_LINE_MAX];
static int nlog;
static bool relay_on[8];
static uint8_t cur_ch;
static jc_persist_t stored;
static bool have_stored;
static int led_mode[JC_LED_COUNT];

static void h_relay(void *ctx, int relay, bool on) { (void)ctx; relay_on[relay] = on; }
static void h_led(void *ctx, int led, jc_led_mode_t m) { (void)ctx; led_mode[led] = (int)m; }
static void h_line(void *ctx, const char *line) {
  (void)ctx;
  if (nlog < LOG_MAX) snprintf(logbuf[nlog++], sizeof logbuf[0], "%s", line);
}
static void h_ch(void *ctx, uint8_t ch) { (void)ctx; cur_ch = ch; }
static bool h_load(void *ctx, jc_persist_t *out) { (void)ctx; if (!have_stored) return false; *out = stored; return true; }
static void h_save(void *ctx, const jc_persist_t *in) { (void)ctx; stored = *in; have_stored = true; }

static jc_hal_t make_hal(void) {
  jc_hal_t h;
  memset(&h, 0, sizeof h);
  h.relay_set = h_relay; h.led_mode = h_led; h.write_line = h_line; h.set_channel = h_ch;
  h.persist_load = h_load; h.persist_save = h_save;
  return h;
}

static bool saw(const char *needle) {
  int i;
  for (i = 0; i < nlog; i++) {
    if (strstr(logbuf[i], needle)) return true;
  }
  return false;
}
static int count(const char *needle) {
  int i, n = 0;
  for (i = 0; i < nlog; i++) {
    if (strstr(logbuf[i], needle)) n++;
  }
  return n;
}
static void reset_world(void) {
  nlog = 0; have_stored = false; cur_ch = 0;
  memset(relay_on, 0, sizeof relay_on);
  memset(led_mode, 0, sizeof led_mode);
}

static const uint8_t BSSID[6] = {0x02, 0, 0, 0, 0, 0xAA};
static const jc_device_cfg_t DEVS[] = {
    {"living", "camera", {0x02, 0, 0, 0, 0, 0x01}, 0, 50000, 3, 20},
    {"fakeplug", "fake_plug", {0x02, 0, 0, 0, 0, 0x02}, 1, 5000, 3, 20},
    {"desk_plug", "plug", {0x02, 0, 0, 0, 0, 0x04}, -1, 20000, 3, 0},
};

static jc_core_t core;
static uint32_t t_ms;

static void start(const jc_config_t *cfg, uint32_t at) {
  jc_hal_t h = make_hal();
  t_ms = at;
  CHECK(jc_init(&core, cfg, DEVS, 3, &h, t_ms) == JC_OK);
}

static void data_frame(int dev, uint16_t len, const uint8_t *bssid, uint8_t fc1) {
  uint8_t f[24];
  memset(f, 0, sizeof f);
  f[0] = 0x08; f[1] = fc1;
  memcpy(f + 4, bssid, 6);
  memcpy(f + 10, DEVS[dev].mac, 6);
  memcpy(f + 16, bssid, 6);
  jc_on_raw_frame(&core, f, sizeof f, len, -50, false, false, core.radio_ch);
}

static void beacon(uint8_t ch) {
  uint8_t f[48];
  size_t n = 36;
  memset(f, 0, sizeof f);
  f[0] = 0x80;
  memset(f + 4, 0xFF, 6);
  memcpy(f + 10, BSSID, 6);
  memcpy(f + 16, BSSID, 6);
  f[n++] = 3; f[n++] = 1; f[n++] = ch;
  jc_on_raw_frame(&core, f, (uint16_t)n, (uint16_t)(n + 4), -40, false, false, core.radio_ch);
}

/* 1초를 흘려보낸다. bps[i] 만큼 각 기기가 집 채널에서 보낸다고 치고, 비컨도 10개 넣는다 */
static void second(uint32_t b0, uint32_t b1, uint32_t b2, bool with_beacons) {
  uint32_t b[3];
  int step, i;
  b[0] = b0; b[1] = b1; b[2] = b2;
  for (step = 0; step < 100; step++) {
    t_ms += 10;
    for (i = 0; i < 3; i++) {
      if (b[i] && core.radio_ch == core.home_ch) data_frame(i, (uint16_t)(b[i] / 100), BSSID, 0x01);
    }
    if (with_beacons && step % 10 == 0 && core.radio_ch == core.home_ch) beacon(core.home_ch);
    jc_tick(&core, t_ms);
  }
}

/* ---------------- 테스트 ---------------- */

static void test_sha256(void) {
  static const uint8_t abc[32] = {0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea, 0x41, 0x41, 0x40,
                                  0xde, 0x5d, 0xae, 0x22, 0x23, 0xb0, 0x03, 0x61, 0xa3, 0x96, 0x17,
                                  0x7a, 0x9c, 0xb4, 0x10, 0xff, 0x61, 0xf2, 0x00, 0x15, 0xad};
  static const uint8_t empty[32] = {0xe3, 0xb0, 0xc4, 0x42, 0x98, 0xfc, 0x1c, 0x14, 0x9a, 0xfb, 0xf4,
                                    0xc8, 0x99, 0x6f, 0xb9, 0x24, 0x27, 0xae, 0x41, 0xe4, 0x64, 0x9b,
                                    0x93, 0x4c, 0xa4, 0x95, 0x99, 0x1b, 0x78, 0x52, 0xb8, 0x55};
  /* "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq" (FIPS 180-4 예시, 두 블록) */
  static const uint8_t two[32] = {0x24, 0x8d, 0x6a, 0x61, 0xd2, 0x06, 0x38, 0xb8, 0xe5, 0xc0, 0x26,
                                  0x93, 0x0c, 0x3e, 0x60, 0x39, 0xa3, 0x3c, 0xe4, 0x59, 0x64, 0xff,
                                  0x21, 0x67, 0xf6, 0xec, 0xed, 0xd4, 0x19, 0xdb, 0x06, 0xc1};
  jc_sha256_t s;
  uint8_t out[32];
  const char *m = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
  size_t i;
  puts("sha256");
  jc_sha256_init(&s); jc_sha256_update(&s, "abc", 3); jc_sha256_final(&s, out);
  CHECK(memcmp(out, abc, 32) == 0);
  jc_sha256_init(&s); jc_sha256_final(&s, out);
  CHECK(memcmp(out, empty, 32) == 0);
  jc_sha256_init(&s); jc_sha256_update(&s, m, strlen(m)); jc_sha256_final(&s, out);
  CHECK(memcmp(out, two, 32) == 0);
  /* 한 바이트씩 넣어도 같은 값 */
  jc_sha256_init(&s);
  for (i = 0; i < strlen(m); i++) jc_sha256_update(&s, m + i, 1);
  jc_sha256_final(&s, out);
  CHECK(memcmp(out, two, 32) == 0);
}

static void test_init_validation(void) {
  jc_config_t cfg;
  jc_hal_t h = make_hal();
  jc_device_cfg_t bad[2];
  puts("init validation");
  reset_world();
  jc_config_defaults(&cfg);
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 0) == JC_OK);
  CHECK(jc_init(&core, &cfg, DEVS, 0, &h, 0) == JC_ERR_TOO_MANY);
  CHECK(jc_init(&core, &cfg, DEVS, 9, &h, 0) == JC_ERR_TOO_MANY);
  cfg.home_channel = 14;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 0) == JC_ERR_BAD_CHANNEL);
  jc_config_defaults(&cfg);
  bad[0] = DEVS[0]; bad[1] = DEVS[1];
  bad[1].name = "Living Room"; /* 대문자와 빈칸은 안 됨 */
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_BAD_NAME);
  bad[1] = DEVS[1]; bad[1].name = "living";
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_DUP);
  bad[1] = DEVS[1]; bad[1].relay = 0; /* 같은 릴레이를 두 기기가 쓰면 안 됨 */
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_DUP);
  bad[1] = DEVS[1]; memcpy(bad[1].mac, DEVS[0].mac, 6);
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_DUP);
  bad[1] = DEVS[1]; bad[1].sustain_sec = 0;
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_BAD_VALUE);
  bad[1] = DEVS[1]; bad[1].name = "7"; /* 번호와 헷갈리는 이름 */
  CHECK(jc_init(&core, &cfg, bad, 2, &h, 0) == JC_ERR_BAD_NAME);
}

static void test_threshold_cut(void) {
  jc_config_t cfg;
  puts("threshold rule");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  start(&cfg, 1000);
  CHECK(relay_on[0] && relay_on[1]);
  second(10000, 0, 0, false);
  second(80000, 0, 0, false);
  second(80000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_NORMAL); /* 아직 2초 */
  second(10000, 0, 0, false);              /* 한 번 내려가면 다시 센다 */
  second(80000, 0, 0, false);
  second(80000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_NORMAL);
  second(80000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_CUT);
  CHECK(!relay_on[0] && relay_on[1]);
  CHECK(count("EVENT") >= 2 && saw(",living,cut_unapproved_upload"));
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_FAST && led_mode[JC_LED_DEVICE(0)] == JC_LED_FAST);
  /* 기준과 정확히 같은 값은 넘은 것이 아니다 */
  reset_world();
  start(&cfg, 1000);
  second(50000, 0, 0, false); second(50000, 0, 0, false); second(50000, 0, 0, false); second(50000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_NORMAL);
}

static void test_learn_mode_and_no_relay(void) {
  jc_config_t cfg;
  int i;
  puts("learn mode, relay-less device");
  reset_world();
  jc_config_defaults(&cfg); /* guard off */
  start(&cfg, 1000);
  for (i = 0; i < 6; i++) second(90000, 0, 30000, false);
  CHECK(core.rt[0].state == JC_ST_NORMAL && relay_on[0]);
  CHECK(count("would_cut_learn_mode") == 1);
  CHECK(count(",desk_plug,alert_unapproved_upload") == 1); /* 릴레이 없는 기기는 알리기만 */
  CHECK(core.rt[2].state == JC_ST_NORMAL);
  /* Pi 의 CUT 은 학습 모드에서도 따른다 (더 안전한 쪽) */
  jc_on_serial_line(&core, "CUT living", t_ms);
  CHECK(core.rt[0].state == JC_ST_CUT && !relay_on[0]);
  jc_on_serial_line(&core, "CUT desk_plug", t_ms);
  CHECK(core.rt[2].state == JC_ST_NORMAL && saw("cut_not_possible_no_relay"));
}

static void test_commands(void) {
  jc_config_t cfg;
  char longline[200];
  puts("serial commands");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  start(&cfg, 1000);
  nlog = 0;
  jc_on_serial_line(&core, "APPROVE living", t_ms);
  jc_on_serial_line(&core, "RESTORE living", t_ms);
  jc_on_serial_line(&core, "approve_all", t_ms);
  jc_on_serial_line(&core, "CUT", t_ms);
  jc_on_serial_line(&core, "CUT nosuch", t_ms);
  jc_on_serial_line(&core, "STATUS now", t_ms);
  CHECK(count("ignored_command") == 3); /* 1초에 3개까지만 기록 */
  CHECK(core.rt[0].state == JC_ST_NORMAL && core.pending == -1);
  second(0, 0, 0, false);
  memset(longline, 'A', sizeof longline - 1);
  longline[sizeof longline - 1] = '\0';
  jc_on_serial_line(&core, longline, t_ms);
  jc_on_serial_line(&core, "", t_ms);
  jc_on_serial_line(&core, "   ", t_ms);
  jc_on_serial_line(&core, "cut living", t_ms); /* 소문자 명령은 없다 */
  CHECK(core.rt[0].state == JC_ST_NORMAL);
  jc_on_serial_line(&core, "  CUT   living \r\n", t_ms);
  CHECK(core.rt[0].state == JC_ST_CUT);
  jc_on_serial_line(&core, "CUT 1", t_ms); /* 번호로도 부를 수 있다 (v0.2 호환) */
  CHECK(core.rt[1].state == JC_ST_CUT);
  nlog = 0;
  jc_on_serial_line(&core, "STATUS", t_ms);
  CHECK(saw("HELLO,") && saw(",living,cut") && saw(",desk_plug,normal") && saw("RADIO,"));
}

static void test_request_and_button(void) {
  jc_config_t cfg;
  int i;
  puts("request, button, approval");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.approve_sec = 10;
  cfg.request_timeout_sec = 5;
  start(&cfg, 1000);

  jc_button_short(&core);
  CHECK(saw("button_no_target") && core.rt[0].state == JC_ST_NORMAL);

  jc_on_serial_line(&core, "REQ living", t_ms);
  CHECK(core.pending == 0 && saw(",living,approval_requested"));
  jc_on_serial_line(&core, "REQ fakeplug", t_ms); /* 다른 요청이 떠 있는 동안은 받지 않는다 */
  CHECK(core.pending == 0 && saw(",fakeplug,req_busy"));
  jc_button_short(&core); /* 요청이 뜨자마자 누른 것은 받지 않는다 */
  CHECK(saw("press_too_early") && core.rt[0].state == JC_ST_NORMAL);
  second(0, 0, 0, false);
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_SLOW && led_mode[JC_LED_DEVICE(0)] == JC_LED_SLOW);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && core.rt[1].state == JC_ST_NORMAL); /* 요청한 기기만 */
  CHECK(core.pending == -1);
  /* 승인 중에는 대량 송신을 막지 않는다 */
  for (i = 0; i < 5; i++) second(90000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_APPROVED && relay_on[0]);
  /* 승인이 끝나면 다시 규칙이 적용된다 */
  for (i = 0; i < 6; i++) second(90000, 0, 0, false);
  CHECK(saw(",living,approval_expired"));
  for (i = 0; i < 4; i++) second(90000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_CUT);

  /* 끊긴 기기가 있으면 다른 요청은 받지 않고, 버튼은 복구가 된다 */
  jc_on_serial_line(&core, "REQ fakeplug", t_ms);
  CHECK(core.pending == -1);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && relay_on[0] && saw(",living,restored_by_button"));
  CHECK(core.rt[1].state == JC_ST_NORMAL);

  /* 요청 시간 초과 */
  nlog = 0;
  jc_on_serial_line(&core, "REQ fakeplug", t_ms);
  for (i = 0; i < 6; i++) second(0, 0, 0, false);
  CHECK(saw(",fakeplug,approval_timeout") && core.pending == -1 && core.rt[1].state == JC_ST_NORMAL);

  /* 길게 누르면 승인을 거둔다 */
  jc_on_serial_line(&core, "REQ fakeplug", t_ms);
  second(0, 0, 0, false);
  jc_button_short(&core);
  CHECK(core.rt[1].state == JC_ST_APPROVED);
  jc_button_long(&core);
  CHECK(core.rt[1].state == JC_ST_NORMAL && saw("approval_revoked_by_button"));
}

static void test_request_cancelled_by_cut(void) {
  jc_config_t cfg;
  int i;
  puts("pending request is cancelled when something gets cut");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  start(&cfg, 1000);
  jc_on_serial_line(&core, "REQ living", t_ms);
  for (i = 0; i < 4; i++) second(0, 20000, 0, false); /* fakeplug 가 기준을 넘음 */
  CHECK(core.rt[1].state == JC_ST_CUT);
  CHECK(core.pending == -1 && saw(",living,approval_cancelled"));
  jc_button_short(&core); /* 이제 버튼은 fakeplug 복구만 뜻한다 */
  CHECK(core.rt[1].state == JC_ST_APPROVED && core.rt[0].state == JC_ST_NORMAL);
}

static void test_rate_limit(void) {
  jc_config_t cfg;
  int i, granted = 0;
  puts("request rate limit");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.request_timeout_sec = 2;
  cfg.req_limit = 3;
  cfg.req_window_sec = 60;
  start(&cfg, 1000);
  for (i = 0; i < 6; i++) {
    jc_on_serial_line(&core, "REQ living", t_ms);
    if (core.pending == 0) granted++;
    second(0, 0, 0, false); second(0, 0, 0, false); second(0, 0, 0, false);
  }
  CHECK(granted == 3 && saw("req_rate_limited"));
  for (i = 0; i < 60; i++) second(0, 0, 0, false); /* 창이 지나면 다시 받는다 */
  jc_on_serial_line(&core, "REQ living", t_ms);
  CHECK(core.pending == 0);
}

static void test_scope_all(void) {
  jc_config_t cfg;
  puts("v0.2 compatible scope (approve all)");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.approve_scope = JC_SCOPE_ALL;
  start(&cfg, 1000);
  jc_on_serial_line(&core, "CUT living", t_ms);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && core.rt[1].state == JC_ST_APPROVED && relay_on[0]);
}

static void test_latch_across_reboot(void) {
  jc_config_t cfg;
  jc_hal_t h = make_hal();
  puts("cut survives reboot");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  start(&cfg, 1000);
  jc_on_serial_line(&core, "CUT living", t_ms);
  CHECK(!relay_on[0]);
  /* 재부팅 (Pi 가 USB 로 칩을 리셋시킨 상황). 저장된 값은 남아 있다 */
  nlog = 0;
  relay_on[0] = true; /* 리셋 순간 핀이 풀렸다고 쳐도 */
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_CUT && !relay_on[0] && relay_on[1]);
  CHECK(saw(",living,cut_latched_at_boot"));
  CHECK(core.persist.boot_count == 2);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && relay_on[0]);
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_NORMAL && relay_on[0]); /* 복구한 뒤의 재부팅은 정상 */
  /* 기기 목록이 바뀌면(펌웨어를 새로 올렸다는 뜻) 옛 기록은 버린다 */
  jc_on_serial_line(&core, "CUT living", 600);
  CHECK(jc_init(&core, &cfg, DEVS, 2, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_NORMAL);
}

static void test_fail_closed_on_blank(void) {
  jc_config_t cfg;
  jc_hal_t h = make_hal();
  puts("blank storage starts cut (fail closed)");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.fail_closed_on_blank = true;
  /* 저장된 것이 없다: 처음 켰거나 누가 저장소를 지웠다 */
  start(&cfg, 1000);
  CHECK(core.rt[0].state == JC_ST_CUT && core.rt[1].state == JC_ST_CUT);
  CHECK(!relay_on[0] && !relay_on[1]);
  CHECK(core.rt[2].state == JC_ST_NORMAL); /* 릴레이가 없는 기기는 끊을 것이 없다 */
  CHECK(count("cut_no_saved_state") == 2);
  /* Pi 는 이 상태를 풀 수 없다 */
  jc_on_serial_line(&core, "REQ living", t_ms);
  CHECK(saw(",living,req_busy"));
  CHECK(core.rt[0].state == JC_ST_CUT);
  /* 한 번 더 재부팅해도 그대로 (저장소가 채워졌다고 풀리면 안 된다) */
  nlog = 0;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_CUT && core.rt[1].state == JC_ST_CUT);
  CHECK(count("cut_latched_at_boot") == 2);
  /* 사람이 버튼을 누르면 풀린다 */
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && core.rt[1].state == JC_ST_APPROVED);
  CHECK(relay_on[0] && relay_on[1]);
  /* 그 뒤의 재부팅은 정상 */
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_NORMAL && relay_on[0]);
  /* 저장소를 다시 지우면(다운로드 모드로 지운 상황) 또 끊긴 채 시작한다 */
  have_stored = false;
  nlog = 0;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_CUT && !relay_on[0]);
  CHECK(core.persist.boot_count == 1);
  /* 옵션을 끄면 예전처럼 켜진 채 시작한다 */
  have_stored = false;
  cfg.fail_closed_on_blank = false;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_NORMAL && relay_on[0]);
}

static void test_frame_parsing(void) {
  jc_config_t cfg;
  uint8_t f[64];
  static const uint8_t other[6] = {0x02, 9, 9, 9, 9, 9};
  puts("frame parsing");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.ap_watch = true;
  memcpy(cfg.ap_bssid, BSSID, 6);
  start(&cfg, 1000);
  t_ms += 100; jc_tick(&core, t_ms);

  data_frame(0, 1000, BSSID, 0x01);  /* To DS: 센다 */
  data_frame(0, 1000, BSSID, 0x00);  /* 직접 보내는 프레임도 그 기기가 쏜 것이므로 센다 */
  data_frame(0, 1000, other, 0x01);  /* 남의 공유기로: 세고, foreign 으로도 표시 */
  CHECK(core.rt[0].acc_bytes == 3000 && core.rt[0].acc_frames == 3 && core.rt[0].acc_foreign == 1);

  memset(f, 0, sizeof f);
  f[0] = 0x08; f[1] = 0x01; memcpy(f + 10, other, 6);
  jc_on_raw_frame(&core, f, 24, 500, -50, false, false, 6); /* 목록에 없는 MAC */
  f[0] = 0x09; memcpy(f + 10, DEVS[0].mac, 6);
  jc_on_raw_frame(&core, f, 24, 500, -50, false, false, 6); /* 버전이 0 이 아님 */
  f[0] = 0x08;
  jc_on_raw_frame(&core, f, 15, 500, -50, false, false, 6); /* 너무 짧음 */
  jc_on_raw_frame(&core, NULL, 24, 500, -50, false, false, 6);
  jc_on_raw_frame(&core, f, 24, 500, -50, false, false, 11); /* 다른 채널에서 받았다고 표시된 프레임 */
  f[0] = 0xB4; /* 제어 프레임(RTS)은 세지 않는다 */
  jc_on_raw_frame(&core, f, 24, 500, -50, false, false, 6);
  CHECK(core.rt[0].acc_bytes == 3000);
  f[0] = 0x88;
  jc_on_raw_frame(&core, f, 24, 700, -60, true, true, 6);
  CHECK(core.rt[0].acc_bytes == 3700 && core.rt[0].acc_ampdu == 1 && core.rt[0].acc_wide == 1);

  /* 비컨: 안에 적힌 채널이 집 채널일 때만 센다. 잘린 정보 요소는 무시 */
  beacon(6);
  beacon(7);
  CHECK(core.acc_beacons == 1 && core.seen_leak_ch == 7);
  memset(f, 0, sizeof f);
  f[0] = 0x80; memcpy(f + 10, BSSID, 6); memcpy(f + 16, BSSID, 6);
  f[36] = 3; f[37] = 200; /* 길이가 프레임 밖을 가리킴 */
  jc_on_raw_frame(&core, f, 40, 44, -40, false, false, 6);
  CHECK(core.acc_beacons == 2); /* 채널 정보를 못 읽었으면 지금 채널로 친다 */
  f[36] = 37; f[37] = 3; f[38] = 0; f[39] = 11; f[40] = 2;
  jc_on_raw_frame(&core, f, 41, 45, -40, false, false, 6);
  CHECK(core.seen_csa_ch == 11);
  memcpy(f + 10, other, 6); /* 남의 공유기 비컨 */
  jc_on_raw_frame(&core, f, 41, 45, -40, false, false, 6);
  CHECK(core.acc_beacons == 3);
}

static void test_millis_wrap(void) {
  jc_config_t cfg;
  int i;
  puts("millis wrap-around (49 days)");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.approve_sec = 6;
  start(&cfg, 0xFFFFE000u); /* 0 으로 돌아가기 약 8초 전 */
  jc_on_serial_line(&core, "REQ living", t_ms);
  second(0, 0, 0, false);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED);
  for (i = 0; i < 4; i++) second(90000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_APPROVED);
  for (i = 0; i < 4; i++) second(90000, 0, 0, false); /* 이 사이에 시계가 0 을 지난다 */
  CHECK(saw("approval_expired"));
  for (i = 0; i < 4; i++) second(90000, 0, 0, false);
  CHECK(core.rt[0].state == JC_ST_CUT);
  CHECK(t_ms < 0x10000u);
}

static void test_button_debounce(void) {
  jc_config_t cfg;
  int i;
  puts("button debounce and long press");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  start(&cfg, 1000);
  jc_on_serial_line(&core, "CUT living", t_ms);
  /* 20ms 짜리 튐은 무시 */
  jc_on_button_level(&core, true, t_ms); t_ms += 20;
  jc_on_button_level(&core, false, t_ms); t_ms += 100;
  jc_on_button_level(&core, false, t_ms);
  CHECK(core.rt[0].state == JC_ST_CUT);
  /* 200ms 눌렀다 떼면 승인 */
  for (i = 0; i < 20; i++) { jc_on_button_level(&core, true, t_ms); t_ms += 10; }
  CHECK(core.rt[0].state == JC_ST_CUT); /* 떼기 전에는 아직 */
  for (i = 0; i < 10; i++) { jc_on_button_level(&core, false, t_ms); t_ms += 10; }
  CHECK(core.rt[0].state == JC_ST_APPROVED);
  /* 2초 넘게 누르면 승인을 거둔다. 뗄 때 또 승인되지 않는다 */
  for (i = 0; i < 250; i++) { jc_on_button_level(&core, true, t_ms); t_ms += 10; }
  CHECK(core.rt[0].state == JC_ST_NORMAL);
  for (i = 0; i < 10; i++) { jc_on_button_level(&core, false, t_ms); t_ms += 10; }
  CHECK(core.rt[0].state == JC_ST_NORMAL);
}

static void test_signing_chain(void);

static uint32_t rnd_state = 12345;
static uint32_t rnd(void) {
  rnd_state = rnd_state * 1664525u + 1013904223u;
  return rnd_state >> 8;
}

/* 아무 바이트나 넣어도 죽지 않는지 (ASan, UBSan 이 지켜본다) */
static void test_fuzz(void) {
  jc_config_t cfg;
  uint8_t f[300];
  char line[80];
  long i;
  puts("fuzz: random frames and serial lines");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.ap_watch = true;
  memcpy(cfg.ap_bssid, BSSID, 6);
  start(&cfg, 1000);
  for (i = 0; i < 400000; i++) {
    uint16_t cap = (uint16_t)(rnd() % sizeof f);
    uint16_t k;
    for (k = 0; k < cap; k++) f[k] = (uint8_t)rnd();
    if (rnd() % 3 == 0 && cap >= 24) { /* 가끔은 우리 기기나 공유기 주소를 넣어 깊이 들어가게 한다 */
      f[0] = (uint8_t)((rnd() % 2) ? 0x80 : 0x08);
      memcpy(f + 10, (rnd() % 2) ? BSSID : DEVS[rnd() % 3].mac, 6);
      memcpy(f + 16, BSSID, 6);
    }
    jc_on_raw_frame(&core, f, cap, (uint16_t)(rnd() % 4096), (int8_t)(rnd() % 100) - 100, rnd() % 2,
                    rnd() % 2, (uint8_t)(rnd() % 3 ? core.radio_ch : rnd() % 16));
    if (i % 50 == 0) {
      size_t n = rnd() % (sizeof line - 1), j;
      for (j = 0; j < n; j++) line[j] = (char)(1 + rnd() % 126);
      line[n] = '\0';
      jc_on_serial_line(&core, line, t_ms);
      t_ms += rnd() % 40;
      jc_on_button_level(&core, rnd() % 7 == 0, t_ms);
      jc_tick(&core, t_ms);
    }
    nlog = 0;
  }
  CHECK(core.started);
  CHECK(core.radio_ch >= JC_CH_MIN && core.radio_ch <= JC_CH_MAX);
  CHECK(core.home_ch >= JC_CH_MIN && core.home_ch <= JC_CH_MAX);
}

/* 서명 사슬: 가짜 서명 함수(다이제스트를 그대로 복사)로 형식과 연결만 확인한다 */
static uint8_t last_digest[32];
static int sign_calls;
static bool fake_sign(void *ctx, const uint8_t digest[32], uint8_t sig[64]) {
  (void)ctx;
  memcpy(last_digest, digest, 32);
  memcpy(sig, digest, 32);
  memcpy(sig + 32, digest, 32);
  sign_calls++;
  return true;
}

static void test_signing_chain(void) {
  jc_config_t cfg;
  jc_hal_t h = make_hal();
  jc_sha256_t s;
  uint8_t head[8] = {0, 0, 0, 1, 0, 0, 0, 1}, zero[32], d1[32];
  const char *first;
  puts("signed event chain");
  reset_world();
  jc_config_defaults(&cfg);
  cfg.sign_events = true;
  h.sign = fake_sign;
  sign_calls = 0;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 1000) == JC_OK);
  CHECK(sign_calls == 1 && saw("SIG,1,1,")); /* 부팅 사건이 첫 기록 */
  first = logbuf[1];
  CHECK(strncmp(first, "EVENT,1000,-,boot_channel_6_guard_off", 37) == 0);
  memset(zero, 0, sizeof zero);
  jc_sha256_init(&s);
  jc_sha256_update(&s, head, 8);
  jc_sha256_update(&s, zero, 32);
  jc_sha256_update(&s, first, strlen(first));
  jc_sha256_final(&s, d1);
  CHECK(memcmp(d1, last_digest, 32) == 0);
  jc_on_serial_line(&core, "CUT living", 1000);
  CHECK(sign_calls == 2 && saw("SIG,1,2,"));
  CHECK(memcmp(d1, last_digest, 32) != 0);
  CHECK(strlen(logbuf[nlog - 1]) == strlen("SIG,1,2,") + 128);
}

int main(void) {
  test_sha256();
  test_init_validation();
  test_threshold_cut();
  test_learn_mode_and_no_relay();
  test_commands();
  test_request_and_button();
  test_request_cancelled_by_cut();
  test_rate_limit();
  test_scope_all();
  test_latch_across_reboot();
  test_fail_closed_on_blank();
  test_frame_parsing();
  test_millis_wrap();
  test_button_debounce();
  test_signing_chain();
  test_fuzz();
  printf("\n%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
