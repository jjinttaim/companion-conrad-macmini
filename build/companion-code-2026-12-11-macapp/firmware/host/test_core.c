/*
  판사 칩 핵심 로직 단위 테스트 (PC 에서 실행, 보드 필요 없음).
  실행:  make -C firmware/host test
  메모리 오류 검사(ASan, UBSan)를 켜고 돌린다. 장면 단위 시험은 pi/tests/test_judge_sim.py 에 있다.
*/
#include <stddef.h>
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
static jc_table_t tstore;      /* 칩 안 저장소의 등록 목록 */
static bool have_table, table_fail;
static int table_saves;

static void h_relay(void *ctx, int relay, bool on) { (void)ctx; relay_on[relay] = on; }
static void h_led(void *ctx, int led, jc_led_mode_t m) { (void)ctx; led_mode[led] = (int)m; }
static void h_line(void *ctx, const char *line) {
  (void)ctx;
  if (nlog < LOG_MAX) snprintf(logbuf[nlog++], sizeof logbuf[0], "%s", line);
}
static void h_ch(void *ctx, uint8_t ch) { (void)ctx; cur_ch = ch; }
static bool h_load(void *ctx, jc_persist_t *out) { (void)ctx; if (!have_stored) return false; *out = stored; return true; }
static void h_save(void *ctx, const jc_persist_t *in) { (void)ctx; stored = *in; have_stored = true; }
static bool h_tload(void *ctx, jc_table_t *out) { (void)ctx; if (!have_table) return false; *out = tstore; return true; }
static bool h_tsave(void *ctx, const jc_table_t *in) {
  (void)ctx;
  if (table_fail) return false;
  tstore = *in; have_table = true; table_saves++;
  return true;
}

static jc_hal_t make_hal(void) {
  jc_hal_t h;
  memset(&h, 0, sizeof h);
  h.relay_set = h_relay; h.led_mode = h_led; h.write_line = h_line; h.set_channel = h_ch;
  h.persist_load = h_load; h.persist_save = h_save;
  h.table_load = h_tload; h.table_save = h_tsave;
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
  have_table = false; table_fail = false; table_saves = 0;
  memset(&tstore, 0, sizeof tstore);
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
  CHECK(jc_init(&core, &cfg, DEVS, 0, &h, 0) == JC_OK); /* v0.4: 펌웨어 목록이 비어도 된다 (버튼으로 등록) */
  CHECK(jc_init(&core, &cfg, NULL, 0, &h, 0) == JC_OK && core.n == 0);
  CHECK(jc_init(&core, &cfg, NULL, 1, &h, 0) == JC_ERR_BAD_VALUE);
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
  /* 기기 목록이 바뀌면(펌웨어를 새로 올렸다는 뜻) 번호가 어긋날 수 있다. 끊긴 기기가 있었다면
     어느 것이었는지 믿을 수 없으니 전원을 끊을 수 있는 기기는 모두 끊은 채 시작한다 (v0.4) */
  jc_on_serial_line(&core, "CUT living", 600);
  nlog = 0;
  CHECK(jc_init(&core, &cfg, DEVS, 2, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_CUT && core.rt[1].state == JC_ST_CUT);
  CHECK(count("cut_list_changed_at_boot") == 2);
  jc_button_short(&core);
  CHECK(core.rt[0].state == JC_ST_APPROVED && relay_on[0] && relay_on[1]);
  /* 끊긴 기기가 없을 때 목록이 바뀌면 그냥 정상으로 시작한다 */
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, 500) == JC_OK);
  CHECK(core.rt[0].state == JC_ST_NORMAL && core.rt[2].state == JC_ST_NORMAL);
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


/* ---------------- 버튼으로 새 기기 등록하기 (v0.4) ---------------- */

/* 전파에 나타나는 기기 하나. 판사 상자의 칸에 꽂혀 있으면 그 칸의 전원을 따른다 */
typedef struct {
  uint8_t mac[6];
  const uint8_t *bssid; /* 붙는 공유기 */
  int relay;            /* 판사 상자의 칸. -1 = 따로 전원을 받는 기기 */
  bool plugged;         /* 꽂혀 있는가 (빼면 false) */
  bool on, joined;
  uint32_t boot_ms;     /* 켜진 뒤 와이파이에 접속하기까지 */
  uint32_t ready_at, next_tx;
  uint32_t period_ms;   /* 데이터 프레임 간격 */
  uint16_t len;         /* 데이터 프레임 하나의 공중 길이 */
} sta_t;

#define MAX_STA 6
static sta_t sta[MAX_STA];
static int nsta;

static sta_t *add_sta(uint8_t last, int relay, uint32_t boot_ms, uint32_t period_ms, uint16_t len) {
  sta_t *x = &sta[nsta++];
  memset(x, 0, sizeof *x);
  x->mac[0] = 0x02; x->mac[4] = 0x3f; x->mac[5] = last;
  x->bssid = BSSID;
  x->relay = relay;
  x->plugged = true;
  x->boot_ms = boot_ms;
  x->period_ms = period_ms;
  x->len = len;
  return x;
}

/* 버튼을 누르기 전부터 와이파이에 붙어 있던 기기 (판사 상자 밖에서 전원을 받음) */
static sta_t *add_connected(uint8_t last, uint32_t period_ms, uint16_t len) {
  sta_t *x = add_sta(last, -1, 0, period_ms, len);
  x->on = true; x->joined = true; x->next_tx = t_ms;
  return x;
}

static void mgmt_frame(uint8_t fc0, const uint8_t *mac, const uint8_t *bssid) {
  uint8_t f[30];
  memset(f, 0, sizeof f);
  f[0] = fc0;
  memcpy(f + 4, bssid, 6); memcpy(f + 10, mac, 6); memcpy(f + 16, bssid, 6);
  jc_on_raw_frame(&core, f, sizeof f, 34, -50, false, false, core.radio_ch);
}

static void eapol_frame(const uint8_t *mac, const uint8_t *bssid) {
  static const uint8_t LLC[8] = {0xAA, 0xAA, 0x03, 0x00, 0x00, 0x00, 0x88, 0x8E};
  uint8_t f[40];
  memset(f, 0, sizeof f);
  f[0] = 0x08; f[1] = 0x01;
  memcpy(f + 4, bssid, 6); memcpy(f + 10, mac, 6); memcpy(f + 16, bssid, 6);
  memcpy(f + 24, LLC, 8);
  jc_on_raw_frame(&core, f, sizeof f, 140, -50, false, false, core.radio_ch);
}

static void sta_data(const sta_t *x) {
  uint8_t f[40];
  memset(f, 0, sizeof f);
  f[0] = 0x88; f[1] = 0x41; /* QoS 데이터, To DS, 암호화됨 */
  memcpy(f + 4, x->bssid, 6); memcpy(f + 10, x->mac, 6); memcpy(f + 16, x->bssid, 6);
  jc_on_raw_frame(&core, f, sizeof f, x->len, -55, false, false, core.radio_ch);
}

/* ms 만큼 시간을 흘린다. 기기들은 전원이 들어오면 켜지고, boot_ms 뒤 접속(인증, 연결, 열쇠 교환)한 뒤
   period_ms 마다 데이터를 보낸다. 판사는 집 채널을 듣고 있을 때만 듣는다. */
static void world_ms(uint32_t ms) {
  const uint32_t end = t_ms + ms;
  while ((int32_t)(end - t_ms) > 0) {
    const bool hear = core.radio_ch == core.home_ch;
    int k;
    t_ms += 10;
    for (k = 0; k < nsta; k++) {
      sta_t *x = &sta[k];
      const bool power = x->plugged && (x->relay < 0 || relay_on[x->relay]);
      if (!power) {
        x->on = false; x->joined = false;
        continue;
      }
      if (!x->on) {
        x->on = true; x->joined = false; x->ready_at = t_ms + x->boot_ms;
        continue;
      }
      if (!x->joined) {
        if ((int32_t)(t_ms - x->ready_at) >= 0) {
          if (hear) {
            mgmt_frame(0xB0, x->mac, x->bssid); /* 인증 */
            mgmt_frame(0x00, x->mac, x->bssid); /* 연결 요청 */
            eapol_frame(x->mac, x->bssid);      /* 열쇠 교환 */
          }
          x->joined = true;
          x->next_tx = t_ms + x->period_ms;
        }
        continue;
      }
      if ((int32_t)(t_ms - x->next_tx) >= 0) {
        if (hear) sta_data(x);
        x->next_tx = t_ms + x->period_ms;
      }
    }
    jc_tick(&core, t_ms);
  }
}

/* 등록 시험의 기본 세상: 차단 켜짐, 공유기 주소 설정, 채널 훑기 끔, 펌웨어 목록의 두 기기가 조금씩 말함 */
static void enroll_world(jc_config_t *cfg, bool with_bssid) {
  reset_world();
  nsta = 0;
  jc_config_defaults(cfg);
  cfg->guard_enabled = true;
  cfg->hunt_enabled = false;
  if (with_bssid) memcpy(cfg->ap_bssid, BSSID, 6);
}

static void enroll_start(const jc_config_t *cfg) {
  sta_t *x;
  start(cfg, 1000);
  x = add_sta(0x01, 0, 500, 200, 200); memcpy(x->mac, DEVS[0].mac, 6); /* living (칸 0) */
  x = add_sta(0x02, 1, 500, 200, 200); memcpy(x->mac, DEVS[1].mac, 6); /* fakeplug (칸 1) */
}

static uint32_t t_fnv(const void *data, size_t len) {
  const uint8_t *p = (const uint8_t *)data;
  uint32_t h = 2166136261u;
  size_t i;
  for (i = 0; i < len; i++) { h ^= p[i]; h *= 16777619u; }
  return h;
}

static void seal(jc_table_t *t) {
  t->magic = JC_TABLE_MAGIC;
  t->check = t_fnv(t, offsetof(jc_table_t, check));
  tstore = *t;
  have_table = true;
}

static void seed_entry(jc_table_t *t, const char *name, uint8_t last, int relay) {
  jc_enrolled_t *e = &t->dev[t->count++];
  memset(e, 0, sizeof *e);
  e->mac[0] = 0x02; e->mac[4] = 0x3f; e->mac[5] = last;
  e->relay = (int8_t)relay;
  e->thresh_bps = 50000; e->sustain_sec = 3;
  snprintf(e->name, sizeof e->name, "%s", name);
}

static void test_enroll_port(void) {
  jc_config_t cfg;
  jc_hal_t h;
  sta_t *cam;
  puts("enroll: hold 5 s, the judge finds the new device and its port by itself");
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  cam = add_sta(0xa2, 3, 4000, 100, 300); /* 칸 3(출력 4)에 꽂은 새 카메라 */
  world_ms(5000);
  CHECK(!relay_on[2] && !relay_on[3] && !cam->on); /* 빈 칸은 꺼져 있어서 아직 안 켜졌다 */
  CHECK(relay_on[0] && relay_on[1]);
  nlog = 0;
  jc_button_hold(&core, 5200);
  CHECK(saw(",scan,12,300") && core.enroll.phase == JC_EN_SCAN);
  CHECK(relay_on[2] && relay_on[3]);
  CHECK(led_mode[JC_LED_BUTTON] != JC_LED_FAST);
  world_ms(1000);
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_SLOW);
  world_ms(25000);
  CHECK(saw(",found,02:00:00:00:3f:a2,probing"));
  CHECK(saw(",probe,2") && saw(",probe,3")); /* 칸 2 를 끊어도 계속 말했다: 칸 2 가 아니다 */
  CHECK(saw("ENROLL,") && saw(",confirm,02:00:00:00:3f:a2,3"));
  CHECK(core.enroll.phase == JC_EN_CONFIRM && led_mode[JC_LED_BUTTON] == JC_LED_FAST);
  /* Pi 는 등록을 확인할 수 없다. 승인 요청도 받지 않는다 */
  jc_on_serial_line(&core, "ENROLL 02:00:00:00:3f:a2", t_ms);
  jc_on_serial_line(&core, "REQ living", t_ms);
  CHECK(saw("ignored_command") && saw(",living,req_busy") && core.pending == -1);
  CHECK(core.n == 3 && !have_table);
  nlog = 0;
  jc_on_serial_line(&core, "STATUS", t_ms);
  CHECK(saw(",state,confirm,02:00:00:00:3f:a2,3"));
  /* 사람이 짧게 한 번 더 누르면 저장 */
  jc_button_short(&core);
  CHECK(core.n == 4 && core.enroll.phase == JC_EN_IDLE);
  CHECK(strcmp(core.dev[3].name, "dev_3fa2") == 0 && core.dev[3].relay == 3);
  CHECK(relay_on[3] && !relay_on[2]); /* 쓰지 않은 빈 칸은 다시 꺼진다 */
  CHECK(have_table && tstore.count == 1 && tstore.dev[0].relay == 3 && tstore.dev[0].learning == 1);
  CHECK(saw(",saved,dev_3fa2,02:00:00:00:3f:a2,3,50000"));
  CHECK(saw(",dev_3fa2,enrolled_by_button"));
  CHECK(saw("DEV,") && saw(",3,dev_3fa2,enrolled,02:00:00:00:3f:a2,3,50000,learning"));
  /* 이제 목록 기기다: 승인 없이 대량으로 보내면 끊긴다 */
  world_ms(3000);
  CHECK(core.rt[3].state == JC_ST_NORMAL);
  cam->len = 9000;
  world_ms(5000);
  CHECK(core.rt[3].state == JC_ST_CUT && !relay_on[3] && saw(",dev_3fa2,cut_unapproved_upload"));
  /* 재부팅해도 등록과 차단이 남는다 */
  h = make_hal();
  nlog = 0;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, t_ms) == JC_OK);
  CHECK(core.n == 4 && core.n_factory == 3 && core.rt[3].state == JC_ST_CUT && !relay_on[3]);
  CHECK(saw(",dev_3fa2,cut_latched_at_boot") && saw("HELLO,") && saw(",judge,0.4.0,6,on,4,"));
  /* 끊긴 기기가 있는 동안 버튼 5초는 등록이 아니다 */
  nlog = 0;
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,device_cut") && core.enroll.phase == JC_EN_IDLE);
  jc_button_short(&core);
  CHECK(core.rt[3].state == JC_ST_APPROVED && relay_on[3]);
  /* Pi 는 등록한 기기도 이름으로 끊을 수 있다 (더 안전한 쪽) */
  jc_on_serial_line(&core, "CUT dev_3fa2", t_ms);
  CHECK(core.rt[3].state == JC_ST_CUT);
}

static void test_enroll_watch_only(void) {
  jc_config_t cfg;
  sta_t *cam;
  puts("enroll: a device already on Wi-Fi is watched only; a new one in the box wins");
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  (void)add_connected(0x51, 500, 200); /* 콘센트에 따로 꽂힌, 이미 접속한 기기 */
  world_ms(3000);
  CHECK(saw("NEWDEV,") && saw(",02:00:00:00:3f:51,seen"));
  nlog = 0;
  jc_button_hold(&core, 6000);
  world_ms(20000);
  CHECK(core.enroll.phase == JC_EN_SCAN); /* 30초 동안은 상자에 꽂은 기기가 켜지기를 기다린다 */
  world_ms(12000);
  CHECK(saw(",found,02:00:00:00:3f:51,already_connected") && saw(",confirm,02:00:00:00:3f:51,-1"));
  jc_button_short(&core);
  CHECK(core.n == 4 && core.dev[3].relay == -1 && strcmp(core.dev[3].name, "dev_3f51") == 0);
  CHECK(!relay_on[2] && !relay_on[3]);
  /* 감시만 하는 기기는 대량 송신을 알리기만 한다 */
  sta[2].len = 30000;
  world_ms(5000);
  CHECK(saw(",dev_3f51,alert_unapproved_upload") && core.rt[3].state == JC_ST_NORMAL);

  /* 이미 붙은 기기를 고른 뒤에, 상자에 꽂은 기기가 늦게 켜지면 그쪽으로 바꾼다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  (void)add_connected(0x51, 500, 200);
  cam = add_sta(0xa2, 2, 40000, 100, 300); /* 켜지는 데 40초 걸리는 카메라, 칸 2 */
  world_ms(2000);
  nlog = 0;
  jc_button_hold(&core, 5000);
  world_ms(33000);
  CHECK(saw(",confirm,02:00:00:00:3f:51,-1"));
  world_ms(100000);
  CHECK(saw(",found,02:00:00:00:3f:a2,probing") && saw(",confirm,02:00:00:00:3f:a2,2"));
  CHECK(!saw(",probe,3")); /* 처음 시험한 칸 2 에서 찾았다 */
  jc_button_short(&core);
  CHECK(core.n == 4 && core.dev[3].relay == 2 && relay_on[2] && !relay_on[3] && cam->on);
}

static void test_enroll_refusals(void) {
  jc_config_t cfg;
  jc_hal_t h;
  jc_device_cfg_t full[8];
  static const char *const NAMES[8] = {"d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7"};
  sta_t *cam;
  int i;
  puts("enroll: refusals, cancel, timeouts, two devices at once");

  /* 저장소가 없는 보드 */
  enroll_world(&cfg, true);
  h = make_hal(); h.table_save = NULL; t_ms = 1000;
  CHECK(jc_init(&core, &cfg, DEVS, 3, &h, t_ms) == JC_OK);
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,no_storage") && !relay_on[2] && core.enroll.phase == JC_EN_IDLE);

  /* 설정으로 꺼 둠 */
  enroll_world(&cfg, true);
  cfg.enroll_enabled = false;
  enroll_start(&cfg);
  jc_button_hold(&core, 5000);
  jc_button_hold(&core, 10000);
  CHECK(saw(",refused,off") && saw(",remove_refused,off") && !relay_on[2]);

  /* 우리 공유기를 모름 (이웃집 기기와 구분할 수 없다) */
  enroll_world(&cfg, false);
  start(&cfg, 1000);
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,network_unknown") && !relay_on[2]);

  /* 끊긴 기기가 있음 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  jc_on_serial_line(&core, "CUT living", t_ms);
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,device_cut"));

  /* 목록이 가득 참 */
  enroll_world(&cfg, true);
  for (i = 0; i < 8; i++) {
    memset(&full[i], 0, sizeof full[i]);
    full[i].name = NAMES[i]; full[i].kind = "sensor";
    full[i].mac[0] = 0x02; full[i].mac[5] = (uint8_t)(0x10 + i);
    full[i].relay = -1; full[i].thresh_bps = 1000; full[i].sustain_sec = 3;
  }
  h = make_hal(); t_ms = 1000;
  CHECK(jc_init(&core, &cfg, full, 8, &h, t_ms) == JC_OK);
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,full"));
  /* 펌웨어 목록이 칸을 쓰지 않으면 칸 0~3 이 모두 빈 칸 (꺼져 있음) */
  CHECK(!relay_on[0] && !relay_on[1] && !relay_on[2] && !relay_on[3]);

  /* 찾는 중에 짧게 누르면 그만둔다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  jc_button_hold(&core, 5000);
  CHECK(relay_on[2] && relay_on[3]);
  world_ms(2000);
  jc_button_short(&core);
  CHECK(saw(",cancelled") && !relay_on[2] && !relay_on[3] && core.enroll.phase == JC_EN_IDLE);
  CHECK(!saw("button_no_target")); /* 승인 버튼으로 해석되지 않았다 */

  /* 길게 눌러도 그만둔다 */
  jc_button_hold(&core, 5000);
  jc_button_long(&core);
  CHECK(count(",cancelled") == 2 && !relay_on[2]);

  /* 새 기기가 끝내 안 나타남 */
  enroll_world(&cfg, true);
  cfg.enroll_scan_sec = 30;
  enroll_start(&cfg);
  jc_button_hold(&core, 5000);
  world_ms(31000);
  CHECK(saw(",failed,no_new_device") && !relay_on[2] && !relay_on[3]);

  /* 두 대가 한꺼번에 켜짐: 어느 것인지 헷갈리므로 그만둔다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  (void)add_sta(0xa2, 2, 3000, 100, 300);
  (void)add_sta(0xa3, 3, 4000, 100, 300);
  jc_button_hold(&core, 5000);
  world_ms(15000);
  CHECK(saw(",failed,ambiguous") && !relay_on[2] && !relay_on[3] && core.n == 3);

  /* 찾았는데 확인 버튼을 안 누름: 아무것도 바뀌지 않고 칸은 다시 꺼진다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  cam = add_sta(0xa2, 2, 2000, 100, 300);
  jc_button_hold(&core, 5000);
  world_ms(20000);
  CHECK(saw(",confirm,02:00:00:00:3f:a2,2"));
  world_ms(61000);
  CHECK(saw(",failed,confirm_timeout") && !relay_on[2] && !cam->on && core.n == 3 && !have_table);

  /* 등록 중에 Pi 가 다른 기기를 끊으면 등록은 그만둔다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  jc_button_hold(&core, 5000);
  jc_on_serial_line(&core, "CUT fakeplug", t_ms);
  CHECK(saw(",aborted,device_cut") && !relay_on[2] && core.enroll.phase == JC_EN_IDLE);

  /* 저장에 실패하면 등록하지 않는다 */
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  (void)add_sta(0xa2, 2, 2000, 100, 300);
  jc_button_hold(&core, 5000);
  world_ms(20000);
  table_fail = true;
  jc_button_short(&core);
  CHECK(saw(",failed,save_failed") && core.n == 3 && !relay_on[2]);
}

static void test_enroll_learns_network(void) {
  jc_config_t cfg;
  static const uint8_t NEIGHBOR[6] = {0x02, 7, 7, 7, 7, 7};
  sta_t *x;
  puts("enroll: home network learned from listed devices, neighbours ignored");
  enroll_world(&cfg, false);
  enroll_start(&cfg);
  jc_button_hold(&core, 5000);
  CHECK(saw(",refused,network_unknown"));
  x = add_connected(0x77, 300, 200); /* 이웃집 공유기에 붙은 기기 */
  x->bssid = NEIGHBOR;
  world_ms(5000);
  CHECK(core.bssid_learned && memcmp(core.learned_bssid, BSSID, 6) == 0);
  CHECK(saw("EVENT,") && saw(",-,home_network_learned"));
  CHECK(!saw("NEWDEV,")); /* 이웃집 기기는 "모르는 기기"가 아니다 */
  (void)add_sta(0xa2, 2, 2000, 100, 300);
  nlog = 0;
  jc_button_hold(&core, 5000);
  world_ms(20000);
  CHECK(saw(",confirm,02:00:00:00:3f:a2,2"));
}

static void test_enroll_remove(void) {
  jc_config_t cfg;
  jc_hal_t h;
  jc_table_t t;
  sta_t *cam;
  puts("remove: hold 10 s removes the one enrolled device that is gone");
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  nlog = 0;
  jc_button_hold(&core, 10000);
  CHECK(saw(",remove_failed,none_enrolled")); /* 펌웨어에 적은 기기는 버튼으로 못 뺀다 */
  cam = add_sta(0xa2, 3, 2000, 100, 300);
  jc_button_hold(&core, 5000);
  world_ms(20000);
  jc_button_short(&core);
  CHECK(core.n == 4 && relay_on[3]);
  world_ms(5000);
  nlog = 0;
  jc_button_hold(&core, 10500);
  CHECK(saw(",remove_failed,none_absent")); /* 지금 말하고 있는 기기는 못 뺀다 */
  cam->plugged = false; /* 사람이 카메라를 뽑았다 */
  world_ms(30000);
  jc_button_hold(&core, 10500);
  CHECK(count(",remove_failed,none_absent") == 2); /* 아직 1분이 안 됐다 */
  world_ms(31000);
  nlog = 0;
  jc_button_hold(&core, 10500);
  CHECK(saw(",remove_confirm,dev_3fa2,02:00:00:00:3f:a2,3"));
  world_ms(100);
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_FAST && core.n == 4);
  jc_on_serial_line(&core, "STATUS", t_ms);
  CHECK(saw(",state,remove_confirm,02:00:00:00:3f:a2,3"));
  jc_button_short(&core);
  CHECK(core.n == 3 && !relay_on[3] && have_table && tstore.count == 0);
  CHECK(saw(",dev_3fa2,removed_by_button") && saw(",removed,dev_3fa2,02:00:00:00:3f:a2,3"));
  CHECK(jc_find_device(&core, "dev_3fa2") < 0);
  jc_on_serial_line(&core, "CUT dev_3fa2", t_ms);
  CHECK(saw("ignored_command"));

  /* 고르는 사이에 다시 나타나면 빼지 않는다 */
  cam->plugged = true;
  jc_button_hold(&core, 5000);
  world_ms(20000);
  jc_button_short(&core);
  CHECK(core.n == 4 && core.dev[3].relay == 3);
  cam->plugged = false;
  world_ms(62000);
  nlog = 0;
  jc_button_hold(&core, 10500);
  CHECK(saw(",remove_confirm,dev_3fa2"));
  cam->plugged = true;
  world_ms(5000);
  CHECK(saw(",remove_failed,came_back") && core.n == 4 && core.enroll.phase == JC_EN_IDLE);

  /* 없어진 등록 기기가 둘이면 어느 것을 뺄지 모르니 그만둔다 */
  enroll_world(&cfg, true);
  memset(&t, 0, sizeof t);
  seed_entry(&t, "dev_aaaa", 0x61, 2);
  seed_entry(&t, "dev_bbbb", 0x62, -1);
  seal(&t);
  enroll_start(&cfg);
  CHECK(core.n == 5 && relay_on[2] && !relay_on[3]);
  world_ms(61000);
  nlog = 0;
  jc_button_hold(&core, 12000);
  CHECK(saw(",remove_failed,ambiguous"));
  /* 30초 넘게 눌린 것은 아무것도 하지 않는다 */
  jc_button_hold(&core, 31000);
  CHECK(saw("button_held_too_long") && core.n == 5);
  (void)h;
}

static void test_enroll_table_load(void) {
  jc_config_t cfg;
  jc_table_t t;
  puts("enrolled table: broken or conflicting entries are not trusted");
  enroll_world(&cfg, true);
  memset(&t, 0, sizeof t);
  seed_entry(&t, "dev_aaaa", 0x61, 2);
  seed_entry(&t, "dev_bbbb", 0x62, 6);  /* 배선되지 않은 칸 */
  seed_entry(&t, "dev_cccc", 0x63, 1);  /* 펌웨어 목록 fakeplug 의 칸 */
  seed_entry(&t, "living", 0x64, -1);   /* 펌웨어 목록과 같은 이름 */
  seed_entry(&t, "dev_dddd", 0x61, 3);  /* 앞의 기기와 같은 MAC */
  seed_entry(&t, "Bad Name", 0x65, -1);
  seal(&t);
  table_saves = 0;
  enroll_start(&cfg);
  CHECK(core.n == 4 && strcmp(core.dev[3].name, "dev_aaaa") == 0 && relay_on[2] && !relay_on[3]);
  CHECK(saw(",-,enrolled_device_dropped") && table_saves == 1 && tstore.count == 1);
  CHECK(saw(",3,dev_aaaa,enrolled,02:00:00:00:3f:61,2,50000,enrolled"));

  /* 깨진 목록: 하나도 믿지 않는다. 그 칸들은 꺼진 채로 */
  enroll_world(&cfg, true);
  memset(&t, 0, sizeof t);
  seed_entry(&t, "dev_aaaa", 0x61, 2);
  seal(&t);
  tstore.dev[0].thresh_bps = 999999; /* 봉인 뒤에 누가 고쳤다 */
  enroll_start(&cfg);
  CHECK(core.n == 3 && !relay_on[2] && saw(",-,enrolled_table_bad"));
  enroll_world(&cfg, true);
  memset(&t, 0, sizeof t);
  t.count = 9;
  seal(&t);
  enroll_start(&cfg);
  CHECK(core.n == 3 && saw(",-,enrolled_table_bad"));

  /* 펌웨어 목록이 0개여도 등록 기기만으로 돈다 */
  enroll_world(&cfg, true);
  memset(&t, 0, sizeof t);
  seed_entry(&t, "dev_aaaa", 0x61, 0);
  seal(&t);
  {
    jc_hal_t h = make_hal();
    t_ms = 1000;
    CHECK(jc_init(&core, &cfg, NULL, 0, &h, t_ms) == JC_OK);
  }
  CHECK(core.n == 1 && core.n_factory == 0 && relay_on[0] && !relay_on[1]);
}

static void test_enroll_learning(void) {
  jc_config_t cfg;
  sta_t *cam;
  puts("enroll: an enrolled device's limit is learned and can only go down");
  enroll_world(&cfg, true);
  cfg.enroll_learn_sec = 20;
  enroll_start(&cfg);
  cam = add_sta(0xa2, 3, 2000, 100, 300); /* 1초에 약 3000 바이트 */
  jc_button_hold(&core, 5000);
  world_ms(20000);
  jc_button_short(&core);
  CHECK(core.n == 4 && core.dev[3].thresh_bps == 50000);
  nlog = 0;
  world_ms(25000);
  CHECK(saw(",learned,dev_3fa2,"));
  CHECK(core.dev[3].thresh_bps >= 9000 && core.dev[3].thresh_bps <= 10000);
  CHECK(tstore.dev[0].learning == 0 && tstore.dev[0].thresh_bps == core.dev[3].thresh_bps);
  CHECK(saw(",3,dev_3fa2,enrolled,02:00:00:00:3f:a2,3,"));
  /* 배운 기준으로 판정한다: 1초에 2만 바이트(처음 기준 5만보다 작음)도 이제는 대량 송신 */
  cam->len = 2000;
  world_ms(5000);
  CHECK(core.rt[3].state == JC_ST_CUT);
}

static void test_enroll_button_levels(void) {
  jc_config_t cfg;
  int i;
  puts("enroll: holding the real button (LED shows how long)");
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  for (i = 0; i < 520; i++) {
    t_ms += 10;
    jc_on_button_level(&core, true, t_ms);
    jc_tick(&core, t_ms);
    if (i == 400) CHECK(led_mode[JC_LED_BUTTON] == JC_LED_OFF);
  }
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_SLOW); /* 5초가 넘었다: 떼면 등록 */
  CHECK(core.enroll.phase == JC_EN_IDLE);         /* 떼기 전에는 아직 */
  for (i = 0; i < 10; i++) { t_ms += 10; jc_on_button_level(&core, false, t_ms); jc_tick(&core, t_ms); }
  CHECK(core.enroll.phase == JC_EN_SCAN && relay_on[2]);
  jc_button_short(&core);
  for (i = 0; i < 1060; i++) {
    t_ms += 10;
    jc_on_button_level(&core, true, t_ms);
    jc_tick(&core, t_ms);
  }
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_FAST); /* 10초가 넘었다: 떼면 빼기 */
  for (i = 0; i < 10; i++) { t_ms += 10; jc_on_button_level(&core, false, t_ms); jc_tick(&core, t_ms); }
  CHECK(saw(",remove_failed,none_enrolled"));
  for (i = 0; i < 3100; i++) {
    t_ms += 10;
    jc_on_button_level(&core, true, t_ms);
    jc_tick(&core, t_ms);
  }
  CHECK(led_mode[JC_LED_BUTTON] == JC_LED_OFF);
  for (i = 0; i < 10; i++) { t_ms += 10; jc_on_button_level(&core, false, t_ms); jc_tick(&core, t_ms); }
  CHECK(saw("button_held_too_long") && core.enroll.phase == JC_EN_IDLE);
}

static void test_newdev_lines(void) {
  jc_config_t cfg;
  sta_t *phone;
  puts("unknown devices on our Wi-Fi are reported and forgotten");
  enroll_world(&cfg, true);
  enroll_start(&cfg);
  phone = add_connected(0x51, 1000, 200);
  world_ms(3000);
  CHECK(count("NEWDEV,") == 1 && saw(",02:00:00:00:3f:51,seen"));
  world_ms(60000);
  CHECK(count("NEWDEV,") == 2); /* 1분마다 다시 알린다 */
  nlog = 0;
  jc_on_serial_line(&core, "STATUS", t_ms);
  CHECK(count("DEV,") == 4 && count("NEWDEV,") == 1 && saw(",state,idle,-,-1"));
  CHECK(count("DEV,") - count("NEWDEV,") == 3);
  phone->plugged = false;
  nlog = 0;
  world_ms(601000);
  CHECK(saw(",02:00:00:00:3f:51,gone") && !core.strangers[0].used);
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
      static const uint8_t FC0[] = {0x80, 0x08, 0x88, 0xB0, 0x00, 0x20};
      f[0] = FC0[rnd() % sizeof FC0];
      if (rnd() % 2) memcpy(f + 4, BSSID, 6);
      memcpy(f + 10, (rnd() % 2) ? BSSID : DEVS[rnd() % 3].mac, 6);
      if (rnd() % 3 == 0) f[15] = (uint8_t)(rnd() % 16); /* 모르는 기기 */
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
      if (rnd() % 200 == 0) jc_button_hold(&core, rnd() % 40000u);
      if (rnd() % 300 == 0) t_ms += rnd() % 200000u; /* 가끔 시간을 크게 건너뛴다 (등록 단계 시간 초과) */
      jc_tick(&core, t_ms);
    }
    nlog = 0;
  }
  CHECK(core.started);
  CHECK(core.n >= 3 && core.n <= JC_MAX_DEVICES);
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
  test_enroll_port();
  test_enroll_watch_only();
  test_enroll_refusals();
  test_enroll_learns_network();
  test_enroll_remove();
  test_enroll_table_load();
  test_enroll_learning();
  test_enroll_button_levels();
  test_newdev_lines();
  test_fuzz();
  printf("\n%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
