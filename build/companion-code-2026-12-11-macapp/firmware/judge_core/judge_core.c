/*
  CompAnIon 판사 칩 핵심 로직 v0.4. 설명은 judge_core.h 맨 위에 있습니다.

  읽는 순서 추천:
    eval_second()  1초마다 하는 판정 (가장 중요한 규칙)
    jc_on_raw_frame()  전파에서 받은 프레임 세기
    jc_on_serial_line()  Pi 가 보낼 수 있는 명령 (CUT, REQ, STATUS 뿐)
    jc_button_short()  사람의 승인과 복구
    hunt_*()  채널 바꾸기 공격 대응
    enroll_*(), probe_*()  버튼으로 새 기기 등록하기 (v0.4)
*/
#include "judge_core.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "jc_sha256.h"

/* a - b 를 밀리초로. millis 가 49일 뒤 0 으로 돌아가도 맞게 계산된다 */
#define DT(a, b) ((int32_t)((uint32_t)(a) - (uint32_t)(b)))

#define JC_SETTLE_MS 30u          /* 채널을 바꾼 뒤 이 시간 동안 받은 프레임은 버림 */
#define JC_MIN_HOME_MS 300u       /* 1초 중 집 채널을 이만큼은 들어야 "잰 1초"로 침 */
#define JC_FOUND_MIN 3u           /* 다른 채널에서 이만큼 프레임이 보여야 "찾았다"고 봄 */
#define JC_AWAY_QUIET_MS 2000u    /* 집 채널에서 이만큼 안 들린 기기만 다른 채널에서 찾는다 */
#define JC_MIN_REQ_SHOW_MS 1000u  /* 승인 요청이 이만큼은 보인 뒤에야 버튼을 받음 */
#define JC_DEBOUNCE_MS 50u
#define JC_RELAY_FAULT_SEC 10     /* 끊은 뒤에도 이 시간 넘게 송신이 보이면 릴레이 고장 알림 */
#define JC_MOVED_SHOW_SEC 60      /* 채널이 바뀐 뒤 경고 LED 를 켜 두는 시간 */
#define JC_IGNORED_PER_SEC 3      /* 1초에 ignored_command 를 이만큼만 기록 */

/* 버튼으로 새 기기 등록하기 (v0.4) */
#define JC_STRANGER_FORGET_MS 600000u /* 10분 동안 안 들린 "모르는 기기"는 잊는다 */
#define JC_NEWDEV_REFRESH_SEC 60      /* 아직 들리는 모르는 기기는 1분마다 다시 알린다 (Mac 쪽 카드 유지용) */
#define JC_ENROLL_OLD_PICK_MS 30000u  /* 등록 모드 전부터 붙어 있던 기기 하나만 보이면, 이만큼 기다린 뒤 "감시만"으로 고른다 */
#define JC_ENROLL_SETTLE_MS 5000u     /* 새로 접속한 기기를 본 뒤, 다른 기기도 함께 붙는지 기다리는 시간 */
#define JC_ENROLL_CONFIRM_MS 60000u   /* 찾은 뒤 확인 버튼을 기다리는 시간 */
#define JC_PROBE_CUT_MS 3000u         /* 칸 찾기: 빈 칸 하나를 끊어 두는 시간 */
#define JC_PROBE_GRACE_MS 500u        /* 끊은 직후 이 시간 안에 들린 프레임은 세지 않는다 (릴레이가 떨어지는 시간) */
#define JC_PROBE_JOIN_MS 120000u      /* 다시 켠 뒤 그 기기가 재접속하기를 기다리는 시간 */
#define JC_REMOVE_ABSENT_MS 60000u    /* 이만큼 안 들린 등록 기기만 버튼으로 뺄 수 있다 */
#define JC_LEARN_MIN_BPS 2000u        /* 배운 기준의 하한 */
#define JC_LEARN_FACTOR 3u            /* 배운 기준 = 배우는 동안의 최댓값 x 3 (원래 기준보다 커지지는 않음) */
#define JC_BSSID_VOTES 5u             /* 목록 기기가 같은 공유기로 이만큼 이어 보내면 그것을 우리 공유기로 삼는다 */

static const char *const STATE_NAME[] = {"normal", "approved", "cut"};

const char *jc_state_name(jc_state_t s) {
  return (s <= JC_ST_CUT) ? STATE_NAME[s] : "?";
}

/* ------------------------------------------------------------------ */
/* 작은 도우미                                                         */
/* ------------------------------------------------------------------ */

static void lock(jc_core_t *c) {
  if (c->hal.lock) c->hal.lock(c->hal.ctx);
}
static void unlock(jc_core_t *c) {
  if (c->hal.unlock) c->hal.unlock(c->hal.ctx);
}

static bool mac_eq(const uint8_t *a, const uint8_t *b) { return memcmp(a, b, 6) == 0; }
static bool mac_zero(const uint8_t *m) { return (m[0] | m[1] | m[2] | m[3] | m[4] | m[5]) == 0; }
static bool mac_group(const uint8_t *m) { return (m[0] & 0x01u) != 0; } /* 여러 곳으로 가는 주소 (방송 등) */

static void mac_str(char out[18], const uint8_t *m) {
  snprintf(out, 18, "%02x:%02x:%02x:%02x:%02x:%02x", m[0], m[1], m[2], m[3], m[4], m[5]);
}

static bool enroll_active(const jc_core_t *c) { return c->enroll.phase != JC_EN_IDLE; }

/* 뒤쪽에 정의된 것들 */
static uint32_t fnv1a(uint32_t h, const void *data, size_t len);
static bool name_ok(const char *s);
static void enroll_finish(jc_core_t *c, int keep_relay);
static void enroll_commit(jc_core_t *c);
static void remove_commit(jc_core_t *c);
static void print_dev(jc_core_t *c, int i);
static void print_strangers(jc_core_t *c);
static void print_enroll_state(jc_core_t *c);

static void out(jc_core_t *c, const char *line) {
  if (c->hal.write_line) c->hal.write_line(c->hal.ctx, line);
}

#if defined(__GNUC__)
#define JC_PRINTF(a, b) __attribute__((format(printf, a, b)))
#else
#define JC_PRINTF(a, b)
#endif

static void outf(jc_core_t *c, const char *fmt, ...) JC_PRINTF(2, 3);
static void eventf(jc_core_t *c, int dev, const char *fmt, ...) JC_PRINTF(3, 4);
static void enrollf(jc_core_t *c, const char *fmt, ...) JC_PRINTF(2, 3);

static void outf(jc_core_t *c, const char *fmt, ...) {
  char buf[JC_LINE_MAX];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  out(c, buf);
}

static void put_be32(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}

/* 사건 기록 한 줄에 서명을 붙인다. 앞 기록의 해시를 다음 기록에 넣는 사슬이라,
   중간 기록을 빼거나 순서를 바꾸면 검증에서 드러난다. */
static void sign_line(jc_core_t *c, const char *line) {
  static const char HEX[] = "0123456789abcdef";
  jc_sha256_t s;
  uint8_t head[8], digest[32], sig[64];
  char buf[JC_LINE_MAX];
  int n, i;

  c->seq++;
  put_be32(head, c->persist.boot_count);
  put_be32(head + 4, c->seq);
  jc_sha256_init(&s);
  jc_sha256_update(&s, head, sizeof head);
  jc_sha256_update(&s, c->chain, sizeof c->chain);
  jc_sha256_update(&s, line, strlen(line));
  jc_sha256_final(&s, digest);
  memcpy(c->chain, digest, sizeof c->chain);

  if (!c->hal.sign(c->hal.ctx, digest, sig)) {
    outf(c, "SIGERR,%lu,%lu", (unsigned long)c->persist.boot_count, (unsigned long)c->seq);
    return;
  }
  n = snprintf(buf, sizeof buf, "SIG,%lu,%lu,", (unsigned long)c->persist.boot_count,
               (unsigned long)c->seq);
  if (n < 0 || (size_t)n + 129 > sizeof buf) return;
  for (i = 0; i < 64; i++) {
    buf[n++] = HEX[sig[i] >> 4];
    buf[n++] = HEX[sig[i] & 0x0F];
  }
  buf[n] = '\0';
  out(c, buf);
}

/* 기록으로 남길 줄 (EVENT, ENROLL). 서명을 켜 두었으면 서명 사슬에 넣는다 */
static void record(jc_core_t *c, const char *line) {
  out(c, line);
  if (c->cfg.sign_events && c->hal.sign) sign_line(c, line);
}

static void event(jc_core_t *c, int dev, const char *what) {
  char buf[JC_LINE_MAX];
  snprintf(buf, sizeof buf, "EVENT,%lu,%s,%s", (unsigned long)c->now_ms,
           dev >= 0 ? c->dev[dev].name : "-", what);
  record(c, buf);
}

/* 등록과 빼기의 진행 상황: ENROLL,<ms>,<what>,... (Mac 화면이 이 줄로 카드를 그린다) */
static void enrollf(jc_core_t *c, const char *fmt, ...) {
  char what[JC_LINE_MAX - 24], buf[JC_LINE_MAX];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(what, sizeof what, fmt, ap);
  va_end(ap);
  snprintf(buf, sizeof buf, "ENROLL,%lu,%s", (unsigned long)c->now_ms, what);
  record(c, buf);
}

static void eventf(jc_core_t *c, int dev, const char *fmt, ...) {
  char what[64];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(what, sizeof what, fmt, ap);
  va_end(ap);
  event(c, dev, what);
}

static void save_persist(jc_core_t *c) {
  uint32_t mask = 0;
  int i;
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].state == JC_ST_CUT) mask |= (1u << i);
  }
  c->persist.magic = JC_PERSIST_MAGIC;
  c->persist.table_hash = c->table_hash;
  c->persist.cut_mask = c->cfg.latch_cut ? mask : 0;
  if (c->hal.persist_save) c->hal.persist_save(c->hal.ctx, &c->persist);
}

static void set_power(jc_core_t *c, int i, bool on) {
  if (c->dev[i].relay >= 0 && c->hal.relay_set) c->hal.relay_set(c->hal.ctx, c->dev[i].relay, on);
}

/* 기기 목록과 상관없이 칸 번호로 릴레이를 켜고 끈다 (빈 칸을 다룰 때) */
static void relay_raw(jc_core_t *c, int r, bool on) {
  if (r >= 0 && r < JC_RELAY_MAX && c->hal.relay_set) c->hal.relay_set(c->hal.ctx, r, on);
}

/* 목록 기기들이 쓰는 칸 */
static uint8_t used_relays(const jc_core_t *c) {
  uint8_t m = 0;
  int i;
  for (i = 0; i < c->n; i++) {
    if (c->dev[i].relay >= 0) m = (uint8_t)(m | (1u << c->dev[i].relay));
  }
  return m;
}

static void set_radio(jc_core_t *c, uint8_t ch) {
  c->radio_ch = ch;
  c->settle_until_ms = c->now_ms + JC_SETTLE_MS;
  if (c->hal.set_channel) c->hal.set_channel(c->hal.ctx, ch);
}

static bool any_cut(const jc_core_t *c) {
  int i;
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].state == JC_ST_CUT) return true;
  }
  return false;
}

/* ------------------------------------------------------------------ */
/* 차단, 승인                                                          */
/* ------------------------------------------------------------------ */

static void cancel_pending(jc_core_t *c, const char *why) {
  if (c->pending >= 0) {
    int p = c->pending;
    c->pending = -1;
    event(c, p, why);
  }
}

/* 전원을 끊는다. why 는 사건 이름 그대로 (예: cut_unapproved_upload) */
static void do_cut(jc_core_t *c, int i, const char *why) {
  jc_dev_rt_t *rt = &c->rt[i];
  if (rt->state == JC_ST_CUT) return;
  rt->state = JC_ST_CUT;
  rt->over_count = 0;
  rt->cut_at_ms = c->now_ms;
  rt->relay_fault_reported = false;
  rt->silent = false; /* 전원이 꺼진 기기가 조용한 것은 당연하다 */
  rt->hunt_done = false;
  set_power(c, i, false);
  save_persist(c);
  event(c, i, why);
  /* 끊긴 기기가 있는 동안 버튼은 "복구" 한 가지 뜻만 갖는다. 다른 기기의 승인 요청은 취소. */
  if (c->cfg.approve_scope == JC_SCOPE_SCOPED) cancel_pending(c, "approval_cancelled");
  /* 등록이나 빼기도 그만둔다. 빈 칸은 다시 꺼진다 */
  if (enroll_active(c)) {
    enrollf(c, "aborted,device_cut");
    enroll_finish(c, -1);
  }
}

/* 규칙 위반을 처리한다. 릴레이가 없는 기기는 알리기만, 학습 모드에서는 기록만 한다. */
static void enforce(jc_core_t *c, int i, const char *reason) {
  char what[48];
  if (c->rt[i].state == JC_ST_CUT) return;
  if (c->dev[i].relay < 0) {
    snprintf(what, sizeof what, "alert_%s", reason);
    event(c, i, what);
  } else if (c->cfg.guard_enabled) {
    snprintf(what, sizeof what, "cut_%s", reason);
    do_cut(c, i, what);
  } else {
    snprintf(what, sizeof what, "would_cut_%s", reason);
    event(c, i, what);
  }
}

/* 버튼으로 기기 하나를 승인한다. 끊겨 있었다면 전원을 되돌린다. */
static void approve_one(jc_core_t *c, int i) {
  jc_dev_rt_t *rt = &c->rt[i];
  if (rt->state == JC_ST_CUT) {
    set_power(c, i, true);
    rt->state = JC_ST_APPROVED;
    save_persist(c);
    event(c, i, "restored_by_button");
    /* 전원이 막 들어왔으니 다시 붙을 때까지 침묵 규칙을 쉬게 한다 */
    rt->grace_until_ms = c->now_ms + (uint32_t)c->cfg.boot_grace_sec * 1000u;
    rt->silent = false;
    rt->hunt_done = false;
    rt->ever_seen = false;
    rt->never_seen_reported = false;
  }
  rt->state = JC_ST_APPROVED;
  rt->approved_until_ms = c->now_ms + (uint32_t)c->cfg.approve_sec * 1000u;
  rt->over_count = 0;
  rt->foreign_count = 0;
  rt->foreign_reported = false;
  event(c, i, "approved_by_button");
}

void jc_button_short(jc_core_t *c) {
  int i;
  /* 등록 중이면 버튼은 등록의 "확인" 또는 "그만두기"다 */
  switch (c->enroll.phase) {
    case JC_EN_CONFIRM: enroll_commit(c); return;
    case JC_EN_REMOVE_CONFIRM: remove_commit(c); return;
    case JC_EN_SCAN:
    case JC_EN_PROBE:
      enrollf(c, "cancelled");
      enroll_finish(c, -1);
      return;
    default: break;
  }
  if (c->cfg.approve_scope == JC_SCOPE_ALL) {
    /* v0.2 방식: 전부 승인 */
    c->pending = -1;
    for (i = 0; i < c->n; i++) approve_one(c, i);
    return;
  }
  if (any_cut(c)) {
    /* 끊긴 기기가 있으면 버튼은 그 기기들의 복구다 */
    for (i = 0; i < c->n; i++) {
      if (c->rt[i].state == JC_ST_CUT) approve_one(c, i);
    }
    return;
  }
  if (c->pending >= 0) {
    if (DT(c->now_ms, c->pending_since_ms) < (int32_t)JC_MIN_REQ_SHOW_MS) {
      event(c, c->pending, "press_too_early");
      return;
    }
    i = c->pending;
    c->pending = -1;
    approve_one(c, i);
    return;
  }
  event(c, -1, "button_no_target");
}

/* 길게 누르면 모든 승인을 거둔다 (더 안전한 쪽). 끊긴 기기는 그대로 둔다. */
void jc_button_long(jc_core_t *c) {
  int i;
  if (enroll_active(c)) {
    enrollf(c, "cancelled");
    enroll_finish(c, -1);
  }
  cancel_pending(c, "approval_cancelled");
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].state == JC_ST_APPROVED) {
      c->rt[i].state = JC_ST_NORMAL;
      c->rt[i].over_count = 0;
      event(c, i, "approval_revoked_by_button");
    }
  }
}

void jc_on_button_level(jc_core_t *c, bool pressed, uint32_t now_ms) {
  if (pressed != c->btn_raw) {
    c->btn_raw = pressed;
    c->btn_change_ms = now_ms;
  }
  if (c->btn_raw != c->btn_stable && DT(now_ms, c->btn_change_ms) >= (int32_t)JC_DEBOUNCE_MS) {
    c->btn_stable = c->btn_raw;
    c->now_ms = now_ms;
    if (c->btn_stable) {
      c->btn_down_ms = now_ms;
      c->btn_long_fired = false;
    } else if (!c->btn_long_fired) {
      jc_button_short(c); /* 짧게 눌렀다 떼면 승인 */
    } else {
      jc_button_hold(c, (uint32_t)DT(now_ms, c->btn_down_ms)); /* 5초, 10초 누른 뒤 뗐다 */
    }
  }
  if (c->btn_stable && !c->btn_long_fired &&
      DT(now_ms, c->btn_down_ms) >= (int32_t)JC_LONG_PRESS_MS) {
    c->btn_long_fired = true;
    c->now_ms = now_ms;
    jc_button_long(c);
  }
}

/* ------------------------------------------------------------------ */
/* Pi 가 보내는 명령                                                   */
/* ------------------------------------------------------------------ */

int jc_find_device(const jc_core_t *c, const char *name) {
  int i;
  if (name == NULL || name[0] == '\0') return -1;
  for (i = 0; i < c->n; i++) {
    if (strcmp(name, c->dev[i].name) == 0) return i;
  }
  /* v0.2 처럼 번호로도 부를 수 있다 ("0", "1" ...) */
  if (name[0] >= '0' && name[0] <= '9' && name[1] == '\0') {
    i = name[0] - '0';
    if (i < c->n) return i;
  }
  return -1;
}

static void handle_req(jc_core_t *c, int i) {
  jc_dev_rt_t *rt = &c->rt[i];
  if (enroll_active(c)) {
    /* 등록하는 동안 버튼은 등록 확인용이다. 승인 요청과 섞이지 않게 받지 않는다 */
    event(c, i, "req_busy");
    return;
  }
  if (c->cfg.approve_scope == JC_SCOPE_SCOPED) {
    /* 버튼의 뜻이 하나로 정해지도록, 다른 요청이 떠 있거나 끊긴 기기가 있으면 받지 않는다.
       같은 기기의 재요청도 대기 시간을 늘리지 않는다 (LED 를 계속 깜빡이게 해서
       사람이 지쳐 누르게 만드는 수법을 막기 위해서). */
    if (c->pending >= 0 || any_cut(c)) {
      event(c, i, "req_busy");
      return;
    }
  }
  if (c->cfg.req_limit > 0) {
    if (rt->req_count == 0 ||
        DT(c->now_ms, rt->req_window_start_ms) >= (int32_t)((uint32_t)c->cfg.req_window_sec * 1000u)) {
      rt->req_window_start_ms = c->now_ms;
      rt->req_count = 0;
    }
    if (rt->req_count >= c->cfg.req_limit) {
      event(c, i, "req_rate_limited");
      return;
    }
    rt->req_count++;
  }
  c->pending = (int8_t)i;
  c->pending_since_ms = c->now_ms;
  event(c, i, "approval_requested");
}

static void print_radio(jc_core_t *c) {
  const char *ap = !c->cfg.ap_watch ? "off" : (c->ap_lost ? "lost" : "ok");
  outf(c, "RADIO,%lu,%u,%lu,%s,%u,%lu", (unsigned long)c->now_ms, (unsigned)c->home_ch,
       (unsigned long)c->last_beacons, ap, c->hunt.phase != JC_HUNT_IDLE ? 1u : 0u,
       (unsigned long)c->home_ms_acc);
}

static void print_hello(jc_core_t *c) {
  outf(c, "HELLO,%lu,judge,%s,%u,%s,%u,%lu", (unsigned long)c->now_ms, JC_FW_VERSION,
       (unsigned)c->home_ch, c->cfg.guard_enabled ? "on" : "off", (unsigned)c->n,
       (unsigned long)c->persist.boot_count);
}

void jc_on_serial_line(jc_core_t *c, const char *line, uint32_t now_ms) {
  char buf[JC_CMD_MAX];
  char *arg;
  size_t len;
  int i;

  c->now_ms = now_ms;
  if (line == NULL) return;
  while (*line == ' ' || *line == '\t') line++;
  len = strlen(line);
  while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == '\n' || line[len - 1] == ' ' ||
                     line[len - 1] == '\t')) {
    len--;
  }
  if (len == 0) return;
  if (len >= sizeof buf) goto ignored;
  memcpy(buf, line, len);
  buf[len] = '\0';

  arg = strchr(buf, ' ');
  if (arg != NULL) {
    *arg++ = '\0';
    while (*arg == ' ') arg++;
  }

  if (strcmp(buf, "CUT") == 0 && arg != NULL) {
    i = jc_find_device(c, arg);
    if (i < 0) goto ignored;
    /* 끊는 쪽은 더 안전한 방향이라 학습 모드에서도 바로 따른다.
       릴레이가 없는 기기는 끊을 수 없으니 알리기만 한다. */
    if (c->dev[i].relay < 0) event(c, i, "cut_not_possible_no_relay");
    else do_cut(c, i, "cut_by_pi_request");
    return;
  }
  if (strcmp(buf, "REQ") == 0 && arg != NULL) {
    i = jc_find_device(c, arg);
    if (i < 0) goto ignored;
    handle_req(c, i);
    return;
  }
  if (strcmp(buf, "STATUS") == 0 && arg == NULL) {
    print_hello(c);
    for (i = 0; i < c->n; i++) print_dev(c, i);
    for (i = 0; i < c->n; i++) event(c, i, STATE_NAME[c->rt[i].state]);
    print_radio(c);
    print_strangers(c);
    print_enroll_state(c);
    return;
  }

ignored:
  /* APPROVE, RESTORE 같은 명령은 일부러 없다. 승인과 복구는 버튼으로만. */
  if (c->ignored_this_sec < JC_IGNORED_PER_SEC) {
    c->ignored_this_sec++;
    event(c, -1, "ignored_command");
  }
}

/* ------------------------------------------------------------------ */
/* 전파에서 받은 프레임                                                */
/* ------------------------------------------------------------------ */

static int find_mac(const jc_core_t *c, const uint8_t *mac) {
  int i;
  for (i = 0; i < c->n; i++) {
    if (mac_eq(mac, c->dev[i].mac)) return i;
  }
  return -1;
}

/* 우리 공유기 주소. 설정(ap_bssid)이 우선이고, 비어 있으면 배운 주소. 모르면 false.
   와이파이 콜백 안이나 잠금 안에서 부른다. */
static bool home_bssid(const jc_core_t *c, uint8_t out_mac[6]) {
  if (!mac_zero(c->cfg.ap_bssid)) {
    memcpy(out_mac, c->cfg.ap_bssid, 6);
    return true;
  }
  if (c->bssid_learned) {
    memcpy(out_mac, c->learned_bssid, 6);
    return true;
  }
  return false;
}

/* 목록 기기가 공유기로 보내는 프레임(To DS)의 받는 쪽 주소를 세어, 같은 주소가 5번 이어지면
   그것을 우리 공유기로 삼는다. 설정에 ap_bssid 가 있으면 그것만 믿는다. 잠금 안에서 부른다. */
static void learn_bssid(jc_core_t *c, const uint8_t *a1) {
  if (c->bssid_learned || !mac_zero(c->cfg.ap_bssid) || mac_group(a1)) return;
  if (c->bssid_votes > 0 && mac_eq(a1, c->bssid_vote)) {
    if (++c->bssid_votes >= JC_BSSID_VOTES) {
      memcpy(c->learned_bssid, a1, 6);
      c->bssid_learned = true;
    }
  } else {
    memcpy(c->bssid_vote, a1, 6);
    c->bssid_votes = 1;
  }
}

/* 와이파이에 막 접속하는 중의 열쇠 교환(EAPOL) 프레임인가. 접속 과정의 프레임은 아직 암호화되지 않는다 */
static bool is_eapol(const uint8_t *f, uint16_t cap_len, uint8_t subtype, uint8_t fc1) {
  static const uint8_t LLC_EAPOL[8] = {0xAA, 0xAA, 0x03, 0x00, 0x00, 0x00, 0x88, 0x8E};
  uint32_t h = (subtype & 0x08u) ? 26u : 24u; /* QoS 데이터는 2바이트 더 */
  if ((fc1 & 0x40u) != 0) return false;       /* 암호화된 프레임 */
  if ((subtype & 0x08u) && (fc1 & 0x80u)) h += 4u; /* HT Control */
  if (h + 8u > cap_len) return false;
  return memcmp(f + h, LLC_EAPOL, sizeof LLC_EAPOL) == 0;
}

/* 우리 공유기와 통신하는, 목록에 없는 기기를 기억한다. join = 접속하는 순간의 프레임. 잠금 안에서 부른다. */
static void stranger_note(jc_core_t *c, const uint8_t *mac, bool join) {
  jc_stranger_t *s = NULL, *oldest = NULL;
  int k;
  for (k = 0; k < JC_MAX_STRANGERS; k++) {
    if (c->strangers[k].used && mac_eq(c->strangers[k].mac, mac)) {
      s = &c->strangers[k];
      break;
    }
  }
  if (s == NULL) {
    for (k = 0; k < JC_MAX_STRANGERS; k++) {
      jc_stranger_t *t = &c->strangers[k];
      if (!t->used) {
        s = t;
        break;
      }
      if (enroll_active(c) && c->enroll.cand == k) continue; /* 지금 등록하려는 기기는 밀어내지 않는다 */
      if (oldest == NULL || DT(oldest->last_ms, t->last_ms) > 0) oldest = t;
    }
    if (s == NULL) s = oldest;
    if (s == NULL) return;
    memset(s, 0, sizeof *s);
    memcpy(s->mac, mac, 6);
    s->used = true;
    s->first_ms = c->now_ms;
  }
  s->last_ms = c->now_ms;
  if (join) {
    s->joined = true;
    s->join_ms = c->now_ms;
    if (s->win_joins < 0xFF) s->win_joins++;
  } else if (s->win_frames < 0xFFFF) {
    s->win_frames++;
  }
}

void jc_on_raw_frame(jc_core_t *c, const uint8_t *f, uint16_t cap_len, uint16_t sig_len,
                     int8_t rssi, bool aggregated, bool wide40, uint8_t rx_channel) {
  uint8_t tuned, fc0, fc1, type, subtype;

  if (!c->started || f == NULL || cap_len < 16) return;
  tuned = c->radio_ch;
  if (rx_channel != 0 && rx_channel != tuned) return;          /* 채널을 바꾸는 중에 남은 프레임 */
  if (DT(c->now_ms, c->settle_until_ms) < 0) return;
  fc0 = f[0];
  fc1 = f[1];
  if ((fc0 & 0x03) != 0) return;                               /* 802.11 버전은 0 뿐 */
  type = (uint8_t)((fc0 >> 2) & 0x03);
  subtype = (uint8_t)((fc0 >> 4) & 0x0F);

  if (type == 2) {
    /* 데이터 프레임. addr2 는 언제나 "이 프레임을 쏜 기기"다.
       공유기로 가는 것(To DS)뿐 아니라 그 기기가 쏜 데이터 프레임을 모두 센다.
       그래야 기기가 공유기를 거치지 않고 직접 내보내는 길도 같이 잡힌다. */
    const uint8_t *a1 = f + 4, *a2 = f + 10;
    const bool to_ds = (fc1 & 0x01) != 0, from_ds = (fc1 & 0x02) != 0;
    const bool uplink = to_ds && !from_ds && tuned == c->home_ch;
    bool foreign = false, to_home = false;
    int i;
    if (c->cfg.ap_watch && to_ds && !from_ds) {
      /* To DS 프레임의 addr1 은 상대 공유기(BSSID). 우리 공유기가 아니면 "남의 공유기" */
      to_home = mac_eq(a1, c->cfg.ap_bssid);
      foreign = !to_home;
    }
    lock(c);
    i = find_mac(c, a2); /* 등록과 빼기로 목록이 바뀔 수 있어서 잠금 안에서 찾는다 */
    if (i < 0) {
      /* 목록에 없는 기기. 우리 공유기로 보내는 것만 기억한다 (이웃집 공유기의 기기는 무시) */
      uint8_t bssid[6];
      if (uplink && !mac_group(a2) && home_bssid(c, bssid) && mac_eq(a1, bssid) && !mac_eq(a2, bssid)) {
        stranger_note(c, a2, is_eapol(f, cap_len, subtype, fc1));
      }
      unlock(c);
      return;
    }
    if (uplink) learn_bssid(c, a1);
    if (tuned == c->home_ch) {
      c->rt[i].acc_bytes += sig_len;
      c->rt[i].acc_frames += 1;
      c->rt[i].acc_rssi += rssi;
      if (aggregated) c->rt[i].acc_ampdu += 1;
      if (wide40) c->rt[i].acc_wide += 1;
      if (foreign) c->rt[i].acc_foreign += 1;
    } else if (c->hunt.phase == JC_HUNT_AWAY &&
               DT(c->now_ms, c->rt[i].last_seen_ms) >= (int32_t)JC_AWAY_QUIET_MS) {
      /* 집 채널에서 방금까지 들리던 기기라면 옆 채널로 새어 들린 것이므로 세지 않는다 */
      if (c->hunt.dev_frames[i] < 0xFFFF) c->hunt.dev_frames[i]++;
      if (foreign && c->hunt.dev_foreign[i] < 0xFFFF) c->hunt.dev_foreign[i]++;
      if (to_home && c->hunt.home_bssid_frames < 0xFFFF) c->hunt.home_bssid_frames++;
    }
    unlock(c);
    return;
  }

  if (type == 0 && (subtype == 0 || subtype == 2 || subtype == 11)) {
    /* 연결 요청(0), 재연결 요청(2), 인증(11): 기기가 우리 와이파이에 막 붙으려는 순간.
       addr1 = 받는 쪽(공유기), addr2 = 보낸 기기 */
    const uint8_t *a1 = f + 4, *a2 = f + 10;
    uint8_t bssid[6];
    if (tuned != c->home_ch || mac_group(a2)) return;
    lock(c);
    if (home_bssid(c, bssid) && mac_eq(a1, bssid) && !mac_eq(a2, bssid) && find_mac(c, a2) < 0) {
      stranger_note(c, a2, true);
    }
    unlock(c);
    return;
  }

  if (type == 0 && (subtype == 8 || subtype == 5)) {
    /* 비컨(8)과 프로브 응답(5): 공유기가 "나 여기 있다"고 알리는 신호 */
    uint8_t ie_ch = 0, ht_ch = 0, csa_ch = 0, true_ch;
    uint16_t off = 36; /* 헤더 24 + 고정 필드 12 */
    if (!c->cfg.ap_watch || cap_len < 24) return;
    if (!mac_eq(f + 10, c->cfg.ap_bssid) || !mac_eq(f + 16, c->cfg.ap_bssid)) return;
    while ((uint32_t)off + 2u <= cap_len) {
      const uint8_t id = f[off], len = f[off + 1];
      if ((uint32_t)off + 2u + len > cap_len) break;
      if (id == 3 && len == 1) ie_ch = f[off + 2];            /* DS Parameter Set: 실제 채널 */
      else if (id == 61 && len >= 1) ht_ch = f[off + 2];      /* HT Operation: 주 채널 */
      else if (id == 37 && len == 3) csa_ch = f[off + 3];     /* Channel Switch Announcement */
      off = (uint16_t)(off + 2u + len);
    }
    /* 2.4GHz 에서는 옆 채널의 비컨도 들릴 수 있어서, 비컨 안에 적힌 채널을 믿는다 */
    if (ie_ch == 0) ie_ch = ht_ch;
    true_ch = (ie_ch >= JC_CH_MIN && ie_ch <= 14) ? ie_ch : tuned;
    lock(c);
    if (tuned == c->home_ch) {
      if (true_ch == c->home_ch) c->acc_beacons++;
      else c->seen_leak_ch = true_ch;
      if (csa_ch >= JC_CH_MIN && csa_ch <= JC_CH_MAX && csa_ch != c->home_ch) c->seen_csa_ch = csa_ch;
    } else if (c->hunt.phase == JC_HUNT_AWAY) {
      if (true_ch == tuned) {
        if (c->hunt.ap_beacons < 0xFFFF) c->hunt.ap_beacons++;
      } else if (true_ch != c->home_ch && true_ch <= JC_CH_MAX) {
        c->hunt.hint_ch = true_ch;
      }
    }
    unlock(c);
  }
}

/* ------------------------------------------------------------------ */
/* 채널 훑기 (채널 바꾸기 공격 대응)                                   */
/*                                                                    */
/* 장악된 Pi 가 핫스팟 채널을 바꾸면 기기들도 따라가고, 고정 채널만 듣는    */
/* 판사에게는 갑자기 조용해진 것으로 보인다. 그래서 공유기 비컨이 사라지거나 */
/* 기기가 조용해지면 1~13 채널을 차례로 잠깐씩 들어 본다.                  */
/*   - 우리 공유기가 다른 채널에 있으면: 그 채널로 따라가 계속 잰다.        */
/*     너무 자주 옮기면(또는 정책이 CUT 이면) 전원을 끊는다.               */
/*   - 우리 기기가 남의 공유기와 통신 중이면: 그 기기를 끊는다.            */
/*   - 어디에도 없으면: 알리고(정책에 따라 끊고) 쉬었다가 다시 찾는다.      */
/* ------------------------------------------------------------------ */

static bool need_hunt(const jc_core_t *c) {
  int i;
  if (!c->cfg.hunt_enabled) return false;
  if (enroll_active(c)) return false; /* 등록하는 동안은 집 채널에 머문다 (새 기기는 집 채널에서 붙는다) */
  if (c->cfg.ap_watch && c->ap_lost) return true;
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].silent && !c->rt[i].hunt_done) return true;
  }
  return false;
}

static void hunt_clear_dwell(jc_core_t *c) {
  int i;
  lock(c);
  for (i = 0; i < JC_MAX_DEVICES; i++) {
    c->hunt.dev_frames[i] = 0;
    c->hunt.dev_foreign[i] = 0;
  }
  c->hunt.home_bssid_frames = 0;
  c->hunt.ap_beacons = 0;
  unlock(c);
}

static void hunt_clear_best(jc_core_t *c) {
  int i;
  c->hunt.best_home_frames = 0;
  c->hunt.best_dev_frames = 0;
  c->hunt.best_home_ch = 0;
  c->hunt.best_dev_ch = 0;
  for (i = 0; i < JC_MAX_DEVICES; i++) {
    c->hunt.best_foreign[i] = 0;
    c->hunt.best_foreign_ch[i] = 0;
  }
}

static void hunt_goto_next(jc_core_t *c) {
  uint8_t ch = c->hunt.next_ch;
  if (c->hunt.hint_ch >= JC_CH_MIN && c->hunt.hint_ch <= JC_CH_MAX && c->hunt.hint_ch != c->home_ch) {
    ch = c->hunt.hint_ch; /* 공유기가 예고했거나 옆에서 샌 채널부터 본다 */
    c->hunt.hint_ch = 0;
  } else {
    if (ch < JC_CH_MIN || ch > JC_CH_MAX) ch = JC_CH_MIN;
    if (ch == c->home_ch) ch = (uint8_t)(ch >= JC_CH_MAX ? JC_CH_MIN : ch + 1);
    c->hunt.next_ch = (uint8_t)(ch >= JC_CH_MAX ? JC_CH_MIN : ch + 1);
    c->hunt.visited++;
  }
  hunt_clear_dwell(c);
  c->hunt.phase = JC_HUNT_AWAY;
  set_radio(c, ch);
  c->hunt.phase_until_ms = c->now_ms + JC_SETTLE_MS + c->cfg.hunt_dwell_ms;
}

static void hunt_start(jc_core_t *c) {
  c->hunt.next_ch = JC_CH_MIN;
  c->hunt.visited = 0;
  c->hunt.sweeps = 0;
  hunt_clear_best(c);
  lock(c);
  if (c->seen_csa_ch) c->hunt.hint_ch = c->seen_csa_ch;
  else if (c->seen_leak_ch) c->hunt.hint_ch = c->seen_leak_ch;
  c->seen_csa_ch = 0;
  c->seen_leak_ch = 0;
  unlock(c);
  event(c, -1, "hunt_start");
  hunt_goto_next(c);
}

static void hunt_stop(jc_core_t *c, bool found) {
  int i;
  c->hunt.phase = JC_HUNT_IDLE;
  if (c->radio_ch != c->home_ch) set_radio(c, c->home_ch);
  if (found) {
    c->hunt.fail_streak = 0;
    c->hunt.cooldown_set = false;
    event(c, -1, "hunt_stop_found");
    return;
  }
  /* 어느 채널에서도 못 찾았다. 조용한 기기는 정책대로 처리하고, 쉬었다가 다시 훑는다.
     쉬는 시간은 못 찾을 때마다 두 배로 늘린다 (최대 16배). 꺼 둔 기기 때문에
     계속 채널을 떠돌면 다른 기기를 재는 시간이 줄어들기 때문이다. */
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].silent && !c->rt[i].hunt_done) {
      c->rt[i].hunt_done = true;
      if (c->cfg.silence_policy == JC_SILENCE_CUT) enforce(c, i, "silent");
    }
  }
  c->hunt.cooldown_until_ms =
      c->now_ms + (((uint32_t)c->cfg.hunt_cooldown_sec * 1000u) << c->hunt.fail_streak);
  c->hunt.cooldown_set = true;
  if (c->hunt.fail_streak < 4) c->hunt.fail_streak++;
  event(c, -1, "hunt_stop_not_found");
}

/* IoT 망 전체가 다른 채널로 옮겨 갔다 */
static void network_moved(jc_core_t *c, uint8_t ch) {
  int i;
  bool hopping;
  eventf(c, -1, "ap_moved_ch_%u", (unsigned)ch);
  if (c->move_count == 0 ||
      DT(c->now_ms, c->move_window_start_ms) >= (int32_t)((uint32_t)c->cfg.move_window_sec * 1000u)) {
    c->move_window_start_ms = c->now_ms;
    c->move_count = 0;
  }
  if (c->move_count < 255) c->move_count++;
  hopping = c->move_count > c->cfg.max_moves;

  /* 새 채널을 집 채널로 삼고 계속 잰다 */
  c->home_ch = ch;
  if (c->radio_ch != ch) set_radio(c, ch);
  c->hunt.phase = JC_HUNT_IDLE;
  c->hunt.cooldown_set = false;
  c->hunt.fail_streak = 0;
  c->ap_lost = false;
  c->ap_miss_sec = 0;
  c->moved_recently = true;
  c->moved_at_ms = c->now_ms;
  c->home_ms_acc = 0;
  for (i = 0; i < c->n; i++) {
    c->rt[i].last_seen_ms = c->now_ms;
    c->rt[i].hunt_done = false;
    c->rt[i].over_count = 0;
  }
  eventf(c, -1, "following_ch_%u", (unsigned)ch);

  if (hopping || c->cfg.move_policy == JC_MOVE_CUT) {
    /* 채널은 고정하기로 한 약속이다. 자꾸 바뀌면 판사의 귀를 막으려는 것으로 보고 끊는다. */
    for (i = 0; i < c->n; i++) {
      if (c->dev[i].relay >= 0) enforce(c, i, hopping ? "channel_hopping" : "channel_moved");
    }
  }
}

/* 다른 채널 하나에 머문 시간이 끝났다. 거기서 본 것을 기록한다. 바로 따라갔으면 true.

   옆 채널의 신호가 새어 들리는 일이 2.4GHz 에서는 흔하다. 그래서
   - 비컨은 그 안에 적힌 채널 번호가 지금 채널과 같을 때만 센다(콜백에서 걸러 둠).
     이 증거는 확실하므로 바로 따라간다.
   - 데이터 프레임은 채널 번호가 없으므로, 한 바퀴를 다 돈 뒤 가장 많이 보인 채널을 고른다.
   어느 쪽이든 "집 채널에서 공유기 신호가 사라진 상태"일 때만 망이 옮겨 갔다고 본다. */
static bool hunt_eval_dwell(jc_core_t *c) {
  uint16_t dev_frames[JC_MAX_DEVICES], dev_foreign[JC_MAX_DEVICES], home_frames, beacons;
  const uint8_t ch = c->radio_ch;
  int i;

  lock(c);
  for (i = 0; i < JC_MAX_DEVICES; i++) {
    dev_frames[i] = c->hunt.dev_frames[i];
    dev_foreign[i] = c->hunt.dev_foreign[i];
  }
  home_frames = c->hunt.home_bssid_frames;
  beacons = c->hunt.ap_beacons;
  unlock(c);

  if (c->cfg.ap_watch && c->ap_lost && beacons >= 1) {
    network_moved(c, ch);
    return true;
  }
  if (home_frames > c->hunt.best_home_frames) {
    c->hunt.best_home_frames = home_frames;
    c->hunt.best_home_ch = ch;
  }
  for (i = 0; i < c->n; i++) {
    if (dev_frames[i] > c->hunt.best_dev_frames) {
      c->hunt.best_dev_frames = dev_frames[i];
      c->hunt.best_dev_ch = ch;
    }
    if (dev_foreign[i] > c->hunt.best_foreign[i]) {
      c->hunt.best_foreign[i] = dev_foreign[i];
      c->hunt.best_foreign_ch[i] = ch;
    }
  }
  return false;
}

/* 한 바퀴를 다 돌았다. 모은 증거로 판단한다. 따라갔으면 true */
static bool hunt_decide_sweep(jc_core_t *c) {
  int i;
  if (c->cfg.ap_watch) {
    if (c->ap_lost && c->hunt.best_home_frames >= JC_FOUND_MIN) {
      /* 비컨은 못 봤지만 우리 기기가 우리 공유기와 다른 채널에서 통신 중이다 */
      network_moved(c, c->hunt.best_home_ch);
      return true;
    }
    for (i = 0; i < c->n; i++) {
      if (c->hunt.best_foreign[i] >= JC_FOUND_MIN && !c->rt[i].foreign_reported) {
        /* 우리 기기가 다른 채널에서 남의 공유기와 통신 중이다 */
        c->rt[i].foreign_reported = true;
        c->rt[i].hunt_done = true;
        eventf(c, i, "device_on_foreign_ap_ch_%u", (unsigned)c->hunt.best_foreign_ch[i]);
        enforce(c, i, "left_network");
      }
    }
  } else if (c->hunt.best_dev_frames >= JC_FOUND_MIN) {
    /* 공유기 주소를 모르면, 조용해진 우리 기기가 가장 많이 보인 채널을 새 집 채널로 본다 */
    network_moved(c, c->hunt.best_dev_ch);
    return true;
  }
  return false;
}

static void hunt_step(jc_core_t *c) {
  if (c->hunt.phase == JC_HUNT_IDLE) return;
  if (DT(c->now_ms, c->hunt.phase_until_ms) < 0) return;

  if (c->hunt.phase == JC_HUNT_AWAY) {
    if (hunt_eval_dwell(c)) return;
    if (c->hunt.visited >= (JC_CH_MAX - JC_CH_MIN)) { /* 집 채널을 뺀 12개를 다 봤다 */
      c->hunt.visited = 0;
      c->hunt.sweeps++;
      if (hunt_decide_sweep(c)) return;
      if (!need_hunt(c)) {
        hunt_stop(c, true);
        return;
      }
      if (c->hunt.sweeps >= c->cfg.hunt_max_sweeps) {
        hunt_stop(c, false);
        return;
      }
      hunt_clear_best(c);
    }
    if (c->cfg.ap_watch && c->ap_lost) {
      hunt_goto_next(c); /* 집 채널에 공유기가 없으니 쉬지 않고 훑는다 */
    } else {
      /* 집 채널에 다른 기기들이 있으니, 사이사이 돌아가서 계속 잰다 */
      set_radio(c, c->home_ch);
      c->hunt.phase = JC_HUNT_HOME;
      c->hunt.phase_until_ms = c->now_ms + c->cfg.hunt_home_ms;
    }
  } else { /* JC_HUNT_HOME */
    if (!need_hunt(c)) {
      hunt_stop(c, true); /* 그사이 기기가 돌아왔다 */
      return;
    }
    hunt_goto_next(c);
  }
}

/* ------------------------------------------------------------------ */
/* LED                                                                 */
/* ------------------------------------------------------------------ */

static void set_led(jc_core_t *c, int led, jc_led_mode_t mode) {
  if (c->led_valid && c->led[led] == mode) return;
  c->led[led] = mode;
  if (c->hal.led_mode) c->hal.led_mode(c->hal.ctx, led, mode);
}

static void update_leds(jc_core_t *c) {
  bool cut = false, approved = false, alert;
  int i;
  for (i = 0; i < c->n; i++) {
    const jc_state_t st = c->rt[i].state;
    jc_led_mode_t m = JC_LED_OFF;
    if (st == JC_ST_CUT) { m = JC_LED_FAST; cut = true; }
    else if (c->pending == i) m = JC_LED_SLOW;
    else if (st == JC_ST_APPROVED) m = JC_LED_ON;
    if (st == JC_ST_APPROVED) approved = true;
    set_led(c, JC_LED_DEVICE(i), m);
  }
  /* 버튼 LED: 빠르게 = 차단됨(누르면 복구), 느리게 = 승인 대기, 켜짐 = 승인 중.
     누르고 있는 동안: 5초가 넘으면 느리게(떼면 등록), 10초가 넘으면 빠르게(떼면 빼기), 30초가 넘으면 꺼짐.
     등록 중: 느리게 = 찾는 중, 빠르게 = 찾았다(짧게 누르면 저장) */
  if (c->btn_stable && DT(c->now_ms, c->btn_down_ms) >= (int32_t)JC_HOLD_ENROLL_MS) {
    const int32_t held = DT(c->now_ms, c->btn_down_ms);
    set_led(c, JC_LED_BUTTON, held >= (int32_t)JC_HOLD_MAX_MS     ? JC_LED_OFF
                              : held >= (int32_t)JC_HOLD_REMOVE_MS ? JC_LED_FAST
                                                                   : JC_LED_SLOW);
  } else if (c->enroll.phase == JC_EN_SCAN || c->enroll.phase == JC_EN_PROBE) {
    set_led(c, JC_LED_BUTTON, JC_LED_SLOW);
  } else if (c->enroll.phase == JC_EN_CONFIRM || c->enroll.phase == JC_EN_REMOVE_CONFIRM) {
    set_led(c, JC_LED_BUTTON, JC_LED_FAST);
  } else if (cut) set_led(c, JC_LED_BUTTON, JC_LED_FAST);
  else if (c->pending >= 0) set_led(c, JC_LED_BUTTON, JC_LED_SLOW);
  else set_led(c, JC_LED_BUTTON, approved ? JC_LED_ON : JC_LED_OFF);

  alert = (c->cfg.ap_watch && c->ap_lost) || c->moved_recently;
  for (i = 0; i < c->n; i++) {
    if (c->rt[i].silent) alert = true;
  }
  set_led(c, JC_LED_ALERT, alert ? JC_LED_ON : JC_LED_OFF);
  c->led_valid = true;
}

/* ------------------------------------------------------------------ */
/* 버튼으로 새 기기 등록하기 (v0.4)                                    */
/*                                                                    */
/* 판사는 Mac 이 알려 주는 MAC 주소를 믿지 않는다. 버튼을 5초 누르면:    */
/*   1. 빈 릴레이 칸(목록 기기가 쓰지 않는 칸)의 전원을 켠다.            */
/*      빈 칸은 평소 꺼져 있으므로, 거기 꽂힌 기기는 지금 처음 켜진다.   */
/*   2. 우리 공유기로 "새로 접속하는"(인증, 연결 요청, 열쇠 교환) 목록 밖  */
/*      기기를 전파에서 직접 찾는다. 두 대 이상이면 헷갈리니 그만둔다.   */
/*   3. 빈 칸을 하나씩 3초 끊어 본다. 끊긴 동안 조용하고, 다시 켜자 새로  */
/*      접속하면 그 칸이다. 어느 칸도 아니면 "감시만" (전원은 못 끊음).   */
/*   4. 버튼 LED 가 빠르게 깜빡이면 짧게 한 번 더 눌러 확인 → 칩 안       */
/*      저장소에 적는다. 확인하지 않으면 아무것도 바뀌지 않는다.          */
/* 10초 누르면: 지금 전파에 없는(1분 넘게 안 들린) 등록 기기가 딱 하나일  */
/* 때만 그 기기를 고르고, 짧게 한 번 더 눌러야 뺀다. 펌웨어에 적은 기기는  */
/* 버튼으로 뺄 수 없다. Pi 의 명령은 그대로 CUT, REQ, STATUS 뿐이다.      */
/* ------------------------------------------------------------------ */

const char *jc_enroll_phase_name(jc_en_phase_t p) {
  static const char *const N[] = {"idle", "scan", "probe", "confirm", "remove_confirm"};
  return ((unsigned)p <= (unsigned)JC_EN_REMOVE_CONFIRM) ? N[p] : "?";
}

static uint32_t table_sum(const jc_table_t *t) {
  return fnv1a(2166136261u, t, offsetof(jc_table_t, check));
}

/* 목록이 바뀌었는지 알아보는 값 (이름, MAC, 칸). 펌웨어 목록만 있으면 v0.3 과 같은 값이 나온다 */
static uint32_t list_hash(const jc_core_t *c) {
  uint32_t h = 2166136261u;
  int i;
  for (i = 0; i < c->n; i++) {
    const jc_device_cfg_t *d = &c->dev[i];
    h = fnv1a(h, d->name, strlen(d->name));
    h = fnv1a(h, d->mac, 6);
    h = fnv1a(h, &d->relay, 1);
  }
  return h;
}

/* 등록 목록(table)을 기기 목록(devtab)의 펌웨어 목록 뒤에 펼친다. 잠금 안에서 부른다 */
static void table_to_devtab(jc_core_t *c) {
  int k;
  for (k = 0; k < c->table.count; k++) {
    const jc_enrolled_t *e = &c->table.dev[k];
    jc_device_cfg_t *d = &c->devtab[c->n_factory + k];
    d->name = e->name;
    d->kind = "enrolled";
    memcpy(d->mac, e->mac, 6);
    d->relay = e->relay;
    d->thresh_bps = e->thresh_bps;
    d->sustain_sec = e->sustain_sec;
    d->silent_sec = e->silent_sec;
  }
  c->n = (uint8_t)(c->n_factory + c->table.count);
}

/* 봉인해서 칩 안 저장소에 적는다. 성공하면 true */
static bool table_store(jc_core_t *c, jc_table_t *t) {
  t->magic = JC_TABLE_MAGIC;
  t->check = table_sum(t);
  return c->hal.table_save != NULL && c->hal.table_save(c->hal.ctx, t);
}

/* DEV,<ms>,<번호>,<이름>,<종류>,<MAC>,<칸>,<기준>,<factory|enrolled|learning> */
static void print_dev(jc_core_t *c, int i) {
  const jc_device_cfg_t *d = &c->dev[i];
  const char *origin = "factory";
  char m[18];
  if (i >= c->n_factory) origin = c->table.dev[i - c->n_factory].learning ? "learning" : "enrolled";
  mac_str(m, d->mac);
  outf(c, "DEV,%lu,%d,%s,%s,%s,%d,%lu,%s", (unsigned long)c->now_ms, i, d->name, d->kind, m,
       (int)d->relay, (unsigned long)d->thresh_bps, origin);
}

/* NEWDEV,<ms>,<MAC>,seen: 우리 와이파이에 붙은 목록 밖 기기 (Mac 앱의 "새 기기를 찾았어요" 카드) */
static void print_strangers(jc_core_t *c) {
  uint8_t macs[JC_MAX_STRANGERS][6];
  char m[18];
  int k, cnt = 0;
  lock(c);
  for (k = 0; k < JC_MAX_STRANGERS; k++) {
    if (c->strangers[k].used && c->strangers[k].reported) memcpy(macs[cnt++], c->strangers[k].mac, 6);
  }
  unlock(c);
  for (k = 0; k < cnt; k++) {
    mac_str(m, macs[k]);
    outf(c, "NEWDEV,%lu,%s,seen", (unsigned long)c->now_ms, m);
  }
}

/* ENROLL,<ms>,state,<단계>,<MAC|->,<칸>. STATUS 에 대한 답 (기록이 아니라 서명하지 않는다) */
static void print_enroll_state(jc_core_t *c) {
  const jc_enroll_t *e = &c->enroll;
  char m[18] = "-";
  int relay = -1;
  if (e->phase == JC_EN_REMOVE_CONFIRM && e->remove_dev >= 0 && e->remove_dev < c->n) {
    mac_str(m, c->dev[e->remove_dev].mac);
    relay = c->dev[e->remove_dev].relay;
  } else if ((e->phase == JC_EN_PROBE || e->phase == JC_EN_CONFIRM) && e->cand >= 0) {
    mac_str(m, c->strangers[e->cand].mac);
    relay = e->phase == JC_EN_PROBE ? e->probe_relay : e->relay;
  }
  outf(c, "ENROLL,%lu,state,%s,%s,%d", (unsigned long)c->now_ms, jc_enroll_phase_name(e->phase), m, relay);
}

static void enroll_reset(jc_core_t *c) {
  memset(&c->enroll, 0, sizeof c->enroll);
  c->enroll.phase = JC_EN_IDLE;
  c->enroll.cand = -1;
  c->enroll.relay = -1;
  c->enroll.remove_dev = -1;
  c->enroll.probe_relay = -1;
}

/* 등록 모드를 끝낸다. 켜 두었던 빈 칸은 다시 끈다 (keep_relay 는 방금 등록한 기기의 칸) */
static void enroll_finish(jc_core_t *c, int keep_relay) {
  const uint8_t used = used_relays(c);
  int r;
  for (r = 0; r < JC_RELAY_MAX; r++) {
    if ((c->enroll.free_mask & (1u << r)) && r != keep_relay && !(used & (1u << r))) relay_raw(c, r, false);
  }
  enroll_reset(c);
}

static void enroll_fail(jc_core_t *c, const char *why) {
  enrollf(c, "failed,%s", why);
  enroll_finish(c, -1);
}

static void enroll_begin(jc_core_t *c) {
  uint8_t bssid[6];
  bool known;
  int r;
  if (!c->cfg.enroll_enabled) { enrollf(c, "refused,off"); return; }
  if (c->hal.table_save == NULL) { enrollf(c, "refused,no_storage"); return; }
  if (enroll_active(c)) { enrollf(c, "refused,busy"); return; }
  if (any_cut(c)) { enrollf(c, "refused,device_cut"); return; } /* 끊긴 기기가 있으면 버튼은 복구 한 가지 뜻 */
  if (c->n >= JC_MAX_DEVICES) { enrollf(c, "refused,full"); return; }
  lock(c);
  known = home_bssid(c, bssid);
  unlock(c);
  if (!known) { enrollf(c, "refused,network_unknown"); return; } /* 이웃집 기기와 구분할 수 없다 */
  if (c->hunt.phase != JC_HUNT_IDLE) {
    c->hunt.phase = JC_HUNT_IDLE;
    if (c->radio_ch != c->home_ch) set_radio(c, c->home_ch);
    event(c, -1, "hunt_paused_for_enroll");
  }
  enroll_reset(c);
  c->enroll.phase = JC_EN_SCAN;
  c->enroll.start_ms = c->now_ms;
  c->enroll.scan_end_ms = c->now_ms + (uint32_t)c->cfg.enroll_scan_sec * 1000u;
  c->enroll.until_ms = c->enroll.scan_end_ms;
  c->enroll.free_mask = (uint8_t)(c->cfg.relay_mask & (uint8_t)~used_relays(c));
  for (r = 0; r < JC_RELAY_MAX; r++) {
    if (c->enroll.free_mask & (1u << r)) relay_raw(c, r, true);
  }
  enrollf(c, "scan,%u,%u", (unsigned)c->enroll.free_mask, (unsigned)c->cfg.enroll_scan_sec);
}

static void enroll_confirm(jc_core_t *c, int relay) {
  jc_enroll_t *e = &c->enroll;
  char m[18];
  e->phase = JC_EN_CONFIRM;
  e->relay = (int8_t)relay;
  e->probe_relay = -1;
  e->until_ms = c->now_ms + JC_ENROLL_CONFIRM_MS;
  /* 이미 붙어 있던 기기를 고른 경우: 등록 모드가 끝날 때까지 새 기기가 오면 그쪽으로 바꾼다 */
  if (e->from_old && DT(e->scan_end_ms, e->until_ms) > 0) e->until_ms = e->scan_end_ms;
  mac_str(m, c->strangers[e->cand].mac);
  enrollf(c, "confirm,%s,%d", m, relay);
}

static void probe_reset_window(jc_core_t *c) {
  jc_stranger_t *s = &c->strangers[c->enroll.cand];
  lock(c);
  s->win_frames = 0;
  s->win_joins = 0;
  unlock(c);
}

/* 아직 시험하지 않은 빈 칸 하나를 끊는다. 남은 칸이 없으면 "감시만" */
static void probe_next(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  int r;
  for (r = 0; r < JC_RELAY_MAX; r++) {
    if (e->todo_mask & (1u << r)) break;
  }
  if (r >= JC_RELAY_MAX) {
    enroll_confirm(c, -1);
    return;
  }
  e->todo_mask = (uint8_t)(e->todo_mask & ~(1u << r));
  e->probe_relay = (int8_t)r;
  e->probe_step = 0;
  e->probe_mark_ms = c->now_ms;
  e->grace_cleared = false;
  probe_reset_window(c);
  relay_raw(c, r, false);
  enrollf(c, "probe,%d", r);
}

static void enroll_pick(jc_core_t *c, int k, bool from_old) {
  jc_enroll_t *e = &c->enroll;
  char m[18];
  e->cand = (int8_t)k;
  e->from_old = from_old;
  mac_str(m, c->strangers[k].mac);
  if (!from_old && e->free_mask != 0) {
    e->phase = JC_EN_PROBE;
    e->todo_mask = e->free_mask;
    enrollf(c, "found,%s,probing", m);
    probe_next(c);
    return;
  }
  enrollf(c, "found,%s,%s", m, from_old ? "already_connected" : "no_free_port");
  enroll_confirm(c, -1);
}

/* 등록 모드 뒤에 새로 접속한 기기를 찾는다 */
static void enroll_scan_step(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  int k, n_new = 0, n_old = 0, new_k = -1, old_k = -1;
  lock(c);
  for (k = 0; k < JC_MAX_STRANGERS; k++) {
    const jc_stranger_t *s = &c->strangers[k];
    if (!s->used) continue;
    if (s->joined && DT(s->join_ms, e->start_ms) >= 0) {
      n_new++; /* 빈 칸 전원을 켠 뒤에 접속했다 */
      new_k = k;
    } else if (DT(s->last_ms, e->start_ms) >= 0) {
      n_old++; /* 전부터 붙어 있었고 지금도 말한다: 빈 칸에 꽂힌 기기일 수 없다 */
      old_k = k;
    }
  }
  unlock(c);
  if (n_new > 0) {
    if (!e->seen_new) {
      e->seen_new = true;
      e->first_new_ms = c->now_ms;
    }
    if (DT(c->now_ms, e->first_new_ms) < (int32_t)JC_ENROLL_SETTLE_MS) return;
    if (n_new > 1) {
      enroll_fail(c, "ambiguous"); /* 두 대 이상이 동시에 붙었다. 한 대씩 해야 한다 */
      return;
    }
    enroll_pick(c, new_k, false);
    return;
  }
  if (e->phase != JC_EN_SCAN) return;
  if (n_old == 1 && DT(c->now_ms, e->start_ms) >= (int32_t)JC_ENROLL_OLD_PICK_MS) {
    enroll_pick(c, old_k, true);
    return;
  }
  if (DT(c->now_ms, e->scan_end_ms) >= 0) enroll_fail(c, n_old > 1 ? "ambiguous" : "no_new_device");
}

/* 칸 찾기. 0단계: 칸을 끊어 둔 동안 그 기기가 조용한가. 1단계: 다시 켠 뒤 새로 접속하는가 */
static void probe_step_run(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  const jc_stranger_t *s = &c->strangers[e->cand];
  uint16_t frames;
  uint8_t joins;
  bool used;
  lock(c);
  used = s->used;
  frames = s->win_frames;
  joins = s->win_joins;
  unlock(c);
  if (!used) {
    enroll_fail(c, "device_lost");
    return;
  }
  if (e->probe_step == 0) {
    if (!e->grace_cleared) {
      if (DT(c->now_ms, e->probe_mark_ms) >= (int32_t)JC_PROBE_GRACE_MS) {
        probe_reset_window(c);
        e->grace_cleared = true;
      }
      return;
    }
    if (frames > 0 || joins > 0) {
      relay_raw(c, e->probe_relay, true); /* 끊었는데도 말한다: 이 칸이 아니다 */
      probe_next(c);
      return;
    }
    if (DT(c->now_ms, e->probe_mark_ms) >= (int32_t)JC_PROBE_CUT_MS) {
      relay_raw(c, e->probe_relay, true); /* 조용했다. 다시 켜고 새로 접속하는지 본다 */
      e->probe_step = 1;
      e->probe_mark_ms = c->now_ms;
      probe_reset_window(c);
    }
    return;
  }
  if (joins > 0) {
    enroll_confirm(c, e->probe_relay); /* 전원이 돌아오자 처음부터 다시 접속했다: 이 칸이다 */
    return;
  }
  /* 다시 접속하지 않고 그냥 말한다(꺼진 적 없음), 또는 끝내 오지 않았다: 다음 칸 */
  if (frames > 0 || DT(c->now_ms, e->probe_mark_ms) >= (int32_t)JC_PROBE_JOIN_MS) probe_next(c);
}

static void make_name(const jc_core_t *c, const uint8_t *mac, char out_name[JC_NAME_MAX]) {
  int k;
  snprintf(out_name, JC_NAME_MAX, "dev_%02x%02x", mac[4], mac[5]);
  if (jc_find_device(c, out_name) < 0) return;
  snprintf(out_name, JC_NAME_MAX, "dev_%02x%02x%02x", mac[3], mac[4], mac[5]);
  if (jc_find_device(c, out_name) < 0) return;
  for (k = 2; k < 10; k++) {
    snprintf(out_name, JC_NAME_MAX, "dev_%02x%02x_%c", mac[4], mac[5], (char)('0' + k));
    if (jc_find_device(c, out_name) < 0) return;
  }
}

/* 확인 버튼: 칩 안 저장소에 적고 목록 뒤에 붙인다 */
static void enroll_commit(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  const int i = c->n;
  const int relay = e->relay;
  jc_table_t t = c->table;
  jc_enrolled_t *ne;
  uint8_t mac[6];
  char m[18];
  if (e->cand < 0) {
    enroll_fail(c, "no_device");
    return;
  }
  memcpy(mac, c->strangers[e->cand].mac, 6);
  if (c->n >= JC_MAX_DEVICES || t.count >= JC_MAX_DEVICES) {
    enroll_fail(c, "full");
    return;
  }
  ne = &t.dev[t.count];
  memset(ne, 0, sizeof *ne);
  memcpy(ne->mac, mac, 6);
  ne->relay = (int8_t)relay;
  ne->sustain_sec = c->cfg.enroll_sustain_sec;
  ne->thresh_bps = c->cfg.enroll_thresh_bps;
  ne->silent_sec = 0; /* 침묵 규칙과 채널 훑기는 펌웨어에 적은 기기로 한다 */
  ne->learning = c->cfg.enroll_learn_sec > 0 ? 1 : 0;
  make_name(c, mac, ne->name);
  t.count++;
  if (!table_store(c, &t)) {
    enroll_fail(c, "save_failed"); /* 저장이 안 되면 아무것도 바꾸지 않는다 */
    return;
  }

  lock(c);
  c->table = t;
  table_to_devtab(c);
  memset(&c->rt[i], 0, sizeof c->rt[i]);
  c->rt[i].state = JC_ST_NORMAL;
  c->rt[i].last_seen_ms = c->now_ms;
  c->rt[i].ever_seen = true;
  c->rt[i].grace_until_ms = c->now_ms + (uint32_t)c->cfg.boot_grace_sec * 1000u;
  c->learn_peak[i] = 0;
  c->learn_secs[i] = 0;
  memset(&c->strangers[e->cand], 0, sizeof c->strangers[0]);
  unlock(c);

  c->table_hash = list_hash(c);
  save_persist(c);
  if (relay >= 0) relay_raw(c, relay, true);
  c->led_valid = false;
  mac_str(m, mac);
  enrollf(c, "saved,%s,%s,%d,%lu", c->dev[i].name, m, relay, (unsigned long)c->dev[i].thresh_bps);
  event(c, i, "enrolled_by_button");
  print_dev(c, i);
  enroll_finish(c, relay);
}

static void remove_begin(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  int i, found = -1, cnt = 0;
  char m[18];
  if (!c->cfg.enroll_enabled) { enrollf(c, "remove_refused,off"); return; }
  if (c->hal.table_save == NULL) { enrollf(c, "remove_refused,no_storage"); return; }
  if (enroll_active(c)) { enrollf(c, "remove_refused,busy"); return; }
  if (any_cut(c)) { enrollf(c, "remove_refused,device_cut"); return; }
  if (c->n <= c->n_factory) { enrollf(c, "remove_failed,none_enrolled"); return; }
  for (i = c->n_factory; i < c->n; i++) {
    const jc_dev_rt_t *rt = &c->rt[i];
    if (rt->state != JC_ST_NORMAL) continue;
    if (DT(c->now_ms, rt->last_seen_ms) < (int32_t)JC_REMOVE_ABSENT_MS) continue; /* 지금 있는 기기는 못 뺀다 */
    found = i;
    cnt++;
  }
  if (cnt == 0) { enrollf(c, "remove_failed,none_absent"); return; }
  if (cnt > 1) { enrollf(c, "remove_failed,ambiguous"); return; } /* 어느 것을 뺄지 사람이 고를 수 없다 */
  enroll_reset(c);
  e->phase = JC_EN_REMOVE_CONFIRM;
  e->remove_dev = (int8_t)found;
  e->start_ms = c->now_ms;
  e->until_ms = c->now_ms + JC_ENROLL_CONFIRM_MS;
  mac_str(m, c->dev[found].mac);
  enrollf(c, "remove_confirm,%s,%s,%d", c->dev[found].name, m, (int)c->dev[found].relay);
}

/* 확인 버튼: 저장소와 목록에서 뺀다. 그 칸은 빈 칸이 되어 꺼진다 */
static void remove_commit(jc_core_t *c) {
  const int i = c->enroll.remove_dev;
  jc_table_t t = c->table;
  char name[JC_NAME_MAX], m[18];
  int8_t relay;
  int j, k;
  if (i < c->n_factory || i >= c->n) {
    enroll_finish(c, -1);
    return;
  }
  k = i - c->n_factory;
  for (j = k; j + 1 < t.count; j++) t.dev[j] = t.dev[j + 1];
  t.count--;
  memset(&t.dev[t.count], 0, sizeof t.dev[0]);
  if (!table_store(c, &t)) {
    enrollf(c, "remove_failed,save_failed");
    enroll_finish(c, -1);
    return;
  }
  event(c, i, "removed_by_button");
  snprintf(name, sizeof name, "%s", c->dev[i].name);
  mac_str(m, c->dev[i].mac);
  relay = c->dev[i].relay;

  lock(c);
  if (i + 1 < c->n) {
    memmove(&c->rt[i], &c->rt[i + 1], sizeof c->rt[0] * (size_t)(c->n - i - 1));
    memmove(&c->learn_peak[i], &c->learn_peak[i + 1], sizeof c->learn_peak[0] * (size_t)(c->n - i - 1));
    memmove(&c->learn_secs[i], &c->learn_secs[i + 1], sizeof c->learn_secs[0] * (size_t)(c->n - i - 1));
  }
  memset(&c->rt[c->n - 1], 0, sizeof c->rt[0]);
  c->learn_peak[c->n - 1] = 0;
  c->learn_secs[c->n - 1] = 0;
  c->table = t;
  table_to_devtab(c);
  for (j = 0; j < JC_MAX_DEVICES; j++) {
    c->hunt.dev_frames[j] = 0;
    c->hunt.dev_foreign[j] = 0;
    c->hunt.best_foreign[j] = 0;
    c->hunt.best_foreign_ch[j] = 0;
  }
  unlock(c);

  if (c->pending == i) c->pending = -1;
  else if (c->pending > i) c->pending--;
  if (relay >= 0) relay_raw(c, relay, false);
  c->table_hash = list_hash(c);
  save_persist(c);
  c->led_valid = false;
  set_led(c, JC_LED_DEVICE(c->n), JC_LED_OFF); /* 마지막 기기 LED 자리가 비었다 */
  enrollf(c, "removed,%s,%s,%d", name, m, (int)relay);
  enroll_finish(c, -1);
}

void jc_button_hold(jc_core_t *c, uint32_t held_ms) {
  if (held_ms >= JC_HOLD_MAX_MS) {
    event(c, -1, "button_held_too_long"); /* 버튼 고장이나 물건에 눌린 것. 아무것도 하지 않는다 */
    return;
  }
  if (held_ms >= JC_HOLD_REMOVE_MS) {
    remove_begin(c);
    return;
  }
  if (held_ms >= JC_HOLD_ENROLL_MS) enroll_begin(c);
}

/* 주 루프에서 매번 */
static void enroll_step(jc_core_t *c) {
  jc_enroll_t *e = &c->enroll;
  switch (e->phase) {
    case JC_EN_SCAN:
      enroll_scan_step(c);
      break;
    case JC_EN_PROBE:
      probe_step_run(c);
      break;
    case JC_EN_CONFIRM:
      if (e->from_old) {
        enroll_scan_step(c);
        if (e->phase != JC_EN_CONFIRM || !e->from_old) break;
      }
      if (DT(c->now_ms, e->until_ms) >= 0) enroll_fail(c, "confirm_timeout");
      break;
    case JC_EN_REMOVE_CONFIRM:
      if (DT(c->rt[e->remove_dev].last_seen_ms, e->start_ms) > 0) {
        enrollf(c, "remove_failed,came_back"); /* 다시 나타났다: 빼지 않는다 */
        enroll_finish(c, -1);
      } else if (DT(c->now_ms, e->until_ms) >= 0) {
        enrollf(c, "remove_failed,timeout");
        enroll_finish(c, -1);
      }
      break;
    default:
      break;
  }
}

/* 버튼으로 등록한 기기의 평소 송신량을 배워서 기준을 낮춘다 (높이지는 않는다) */
static void learn_second(jc_core_t *c, int i, uint32_t bps) {
  const int k = i - c->n_factory;
  uint64_t t;
  if (k < 0 || !c->table.dev[k].learning || c->cfg.enroll_learn_sec == 0) return;
  if (bps > c->learn_peak[i]) c->learn_peak[i] = bps;
  if (++c->learn_secs[i] < c->cfg.enroll_learn_sec) return;
  t = (uint64_t)c->learn_peak[i] * JC_LEARN_FACTOR;
  if (t < JC_LEARN_MIN_BPS) t = JC_LEARN_MIN_BPS;
  if (t > c->table.dev[k].thresh_bps) t = c->table.dev[k].thresh_bps;
  {
    jc_table_t nt = c->table;
    nt.dev[k].thresh_bps = (uint32_t)t;
    nt.dev[k].learning = 0;
    if (!table_store(c, &nt)) {
      event(c, i, "learn_save_failed"); /* 저장이 안 되면 처음부터 다시 배운다 */
      c->learn_secs[i] = 0;
      c->learn_peak[i] = 0;
      return;
    }
    c->table = nt;
  }
  c->devtab[i].thresh_bps = (uint32_t)t;
  enrollf(c, "learned,%s,%lu", c->dev[i].name, (unsigned long)t);
  print_dev(c, i);
}

/* 1초마다: 모르는 기기 알리기, 오래 안 들린 것 잊기 */
static void strangers_second(jc_core_t *c) {
  const bool refresh = c->newdev_refresh_sec == 0;
  char m[18];
  int k;
  if (refresh) c->newdev_refresh_sec = JC_NEWDEV_REFRESH_SEC;
  c->newdev_refresh_sec--;
  for (k = 0; k < JC_MAX_STRANGERS; k++) {
    jc_stranger_t *s = &c->strangers[k];
    uint8_t mac[6];
    int what = 0; /* 1 = seen, 2 = gone */
    lock(c);
    if (s->used) {
      const bool is_cand = enroll_active(c) && c->enroll.cand == k;
      const int32_t quiet = DT(c->now_ms, s->last_ms);
      memcpy(mac, s->mac, 6);
      if (!is_cand && quiet >= (int32_t)JC_STRANGER_FORGET_MS) {
        if (s->reported) what = 2;
        memset(s, 0, sizeof *s);
      } else if (!s->reported || (refresh && quiet < JC_NEWDEV_REFRESH_SEC * 1000)) {
        s->reported = true;
        what = 1;
      }
    }
    unlock(c);
    if (what != 0) {
      mac_str(m, mac);
      outf(c, "NEWDEV,%lu,%s,%s", (unsigned long)c->now_ms, m, what == 1 ? "seen" : "gone");
    }
  }
}

/* ------------------------------------------------------------------ */
/* 1초마다 하는 판정                                                   */
/* ------------------------------------------------------------------ */

static void eval_device(jc_core_t *c, int i, uint32_t home_ms, bool measured) {
  const jc_device_cfg_t *d = &c->dev[i];
  jc_dev_rt_t *rt = &c->rt[i];
  uint32_t bytes, frames, ampdu, wide, foreign, bps;
  int32_t rssi_sum;
  int rssi_avg;

  lock(c);
  bytes = rt->acc_bytes; frames = rt->acc_frames; rssi_sum = rt->acc_rssi;
  ampdu = rt->acc_ampdu; wide = rt->acc_wide; foreign = rt->acc_foreign;
  rt->acc_bytes = 0; rt->acc_frames = 0; rt->acc_rssi = 0;
  rt->acc_ampdu = 0; rt->acc_wide = 0; rt->acc_foreign = 0;
  unlock(c);

  rssi_avg = frames ? (int)(rssi_sum / (int32_t)frames) : 0;
  /* 다른 채널을 훑느라 1초를 다 못 들었으면, 들은 시간에 맞춰 1초 값으로 환산한다 */
  bps = bytes;
  if (measured && home_ms < 1000u) bps = (uint32_t)(((uint64_t)bytes * 1000u) / home_ms);
  rt->last_bps = bps;
  rt->last_frames = frames;
  /* 승인받은 동안의 송신은 "평소"가 아니므로 배우지 않는다 */
  if (i >= c->n_factory && measured && rt->state == JC_ST_NORMAL) learn_second(c, i, bps);

  if (frames > 0) {
    rt->last_seen_ms = c->now_ms;
    rt->ever_seen = true;
    if (rt->silent) {
      rt->silent = false;
      rt->hunt_done = false;
      event(c, i, "device_back");
    }
  }

  /* 승인 시간이 끝났는지 */
  if (rt->state == JC_ST_APPROVED && DT(c->now_ms, rt->approved_until_ms) >= 0) {
    rt->state = JC_ST_NORMAL;
    rt->over_count = 0;
    event(c, i, "approval_expired");
  }

  /* 규칙 1: 승인 없는 대량 송신이 sustain_sec 초 이어지면 차단 */
  if (rt->state == JC_ST_NORMAL && measured) {
    if (bps > d->thresh_bps) {
      if (rt->over_count < 255) rt->over_count++;
    } else {
      rt->over_count = 0;
    }
    if (rt->over_count >= d->sustain_sec) {
      if (d->relay < 0) {
        if (rt->over_count == d->sustain_sec) event(c, i, "alert_unapproved_upload");
      } else if (c->cfg.guard_enabled) {
        do_cut(c, i, "cut_unapproved_upload");
      } else if (rt->over_count == d->sustain_sec) {
        event(c, i, "would_cut_learn_mode");
      }
    }
  }

  /* 규칙 2: 우리 기기가 같은 채널의 남의 공유기와 통신하면 (승인 중이어도) 차단 */
  if (rt->state != JC_ST_CUT && measured) {
    if (foreign >= JC_FOUND_MIN) {
      if (rt->foreign_count < 255) rt->foreign_count++;
      if (rt->foreign_count >= 2 && !rt->foreign_reported) {
        rt->foreign_reported = true;
        eventf(c, i, "device_on_foreign_ap_ch_%u", (unsigned)c->home_ch);
        enforce(c, i, "left_network");
      }
    } else {
      rt->foreign_count = 0;
      if (frames > 0) rt->foreign_reported = false;
    }
  }

  /* 규칙 3: 평소 신호를 내던 기기가 조용해짐 (채널, 공유기, MAC 을 바꿨을 수 있다) */
  if (d->silent_sec > 0 && c->cfg.silence_policy != JC_SILENCE_OFF && rt->state != JC_ST_CUT &&
      !rt->silent && DT(c->now_ms, rt->grace_until_ms) >= 0) {
    if (!rt->ever_seen) {
      if (!rt->never_seen_reported) {
        rt->never_seen_reported = true;
        rt->silent = true;
        event(c, i, "device_never_seen"); /* MAC 이 틀렸거나, 꺼져 있거나, 다른 채널에 있음 */
      }
    } else if (DT(c->now_ms, rt->last_seen_ms) >= (int32_t)((uint32_t)d->silent_sec * 1000u)) {
      rt->silent = true;
      event(c, i, "device_silent");
    }
    if (rt->silent && !c->cfg.hunt_enabled && c->cfg.silence_policy == JC_SILENCE_CUT) {
      enforce(c, i, "silent");
    }
  }

  /* 끊었는데도 계속 송신이 보이면 릴레이가 안 풀린 것 (3.3V 구동 문제 등) */
  if (rt->state == JC_ST_CUT && d->relay >= 0 && frames > 0 && !rt->relay_fault_reported &&
      DT(c->now_ms, rt->cut_at_ms) >= JC_RELAY_FAULT_SEC * 1000) {
    rt->relay_fault_reported = true;
    event(c, i, "relay_fault_still_transmitting");
  }

  outf(c, "STAT,%lu,%s,%lu,%lu,%d,%s,%s,%lu,%lu,%lu", (unsigned long)c->now_ms, d->name,
       (unsigned long)bps, (unsigned long)frames, rssi_avg, STATE_NAME[rt->state], d->kind,
       (unsigned long)ampdu, (unsigned long)wide, (unsigned long)foreign);
}

static void eval_second(jc_core_t *c) {
  const uint32_t home_ms = c->home_ms_acc > 1000u ? 1000u : c->home_ms_acc;
  const bool measured = home_ms >= JC_MIN_HOME_MS;
  uint32_t beacons;
  int i;

  c->ignored_this_sec = 0;
  for (i = 0; i < c->n; i++) eval_device(c, i, home_ms, measured);

  /* 공유기 신호(비컨) 감시 */
  lock(c);
  beacons = c->acc_beacons;
  c->acc_beacons = 0;
  unlock(c);
  c->last_beacons = beacons;
  if (c->cfg.ap_watch && measured) {
    if (beacons > 0) {
      c->ap_miss_sec = 0;
      c->ap_ever_seen = true;
      if (c->ap_lost) {
        c->ap_lost = false;
        event(c, -1, "ap_back");
      }
    } else {
      if (c->ap_miss_sec < 255) c->ap_miss_sec++;
      /* 공유기가 채널을 옮긴다고 예고(CSA)했다면 더 빨리 반응한다 */
      if (!c->ap_lost && (c->ap_miss_sec >= c->cfg.ap_lost_sec || (c->seen_csa_ch && c->ap_miss_sec >= 1))) {
        c->ap_lost = true;
        event(c, -1, c->ap_ever_seen ? "ap_lost" : "ap_never_seen");
      }
    }
  }

  /* 승인 요청 시간 초과 */
  if (c->pending >= 0 &&
      DT(c->now_ms, c->pending_since_ms) >= (int32_t)((uint32_t)c->cfg.request_timeout_sec * 1000u)) {
    cancel_pending(c, "approval_timeout");
  }

  if (c->moved_recently && DT(c->now_ms, c->moved_at_ms) >= JC_MOVED_SHOW_SEC * 1000) {
    c->moved_recently = false;
  }

  print_radio(c);
  c->home_ms_acc = 0;

  /* 우리 와이파이에 붙은 목록 밖 기기 */
  if (c->bssid_learned && !c->bssid_reported) {
    c->bssid_reported = true;
    event(c, -1, "home_network_learned");
  }
  strangers_second(c);

  /* 다른 채널을 훑어야 하나 */
  if (c->hunt.phase == JC_HUNT_IDLE) {
    if (c->hunt.cooldown_set && DT(c->now_ms, c->hunt.cooldown_until_ms) >= 0) {
      /* 쉬는 시간이 끝났다. 아직 조용한 기기가 있으면 다시 찾아본다 */
      c->hunt.cooldown_set = false;
      for (i = 0; i < c->n; i++) {
        if (c->rt[i].silent && c->rt[i].state != JC_ST_CUT && !c->rt[i].foreign_reported) {
          c->rt[i].hunt_done = false;
        }
      }
    }
    if (!c->hunt.cooldown_set && need_hunt(c)) hunt_start(c);
  }
}

void jc_tick(jc_core_t *c, uint32_t now_ms) {
  uint32_t dt;
  int guard = 0;
  if (!c->started) return;
  dt = now_ms - c->last_tick_ms;
  if (dt > 1000u) dt = 1000u;
  /* 집 채널을 제대로 듣고 있던 시간만 더한다 */
  if (c->radio_ch == c->home_ch && DT(c->last_tick_ms, c->settle_until_ms) >= 0) c->home_ms_acc += dt;
  c->last_tick_ms = now_ms;
  c->now_ms = now_ms;

  hunt_step(c);
  enroll_step(c);
  while (DT(now_ms, c->sec_start_ms) >= 1000) {
    c->sec_start_ms += 1000u;
    eval_second(c);
    if (++guard >= 3) { /* 주 루프가 오래 멈췄다면 밀린 초를 다 따라가지 않는다 */
      c->sec_start_ms = now_ms;
      break;
    }
  }
  update_leds(c);
}

/* ------------------------------------------------------------------ */
/* 시작                                                                */
/* ------------------------------------------------------------------ */

void jc_config_defaults(jc_config_t *cfg) {
  memset(cfg, 0, sizeof *cfg);
  cfg->home_channel = 6;
  cfg->guard_enabled = false;
  cfg->approve_sec = 300;
  cfg->request_timeout_sec = 30;
  cfg->approve_scope = JC_SCOPE_SCOPED;
  cfg->req_limit = 4;
  cfg->req_window_sec = 600;
  cfg->ap_watch = false;
  cfg->ap_lost_sec = 3;
  cfg->silence_policy = JC_SILENCE_ALERT;
  cfg->boot_grace_sec = 90;
  cfg->hunt_enabled = true;
  cfg->hunt_dwell_ms = 220;
  cfg->hunt_home_ms = 780;
  cfg->hunt_max_sweeps = 3;
  cfg->hunt_cooldown_sec = 60;
  cfg->move_policy = JC_MOVE_FOLLOW;
  cfg->max_moves = 2;
  cfg->move_window_sec = 600;
  cfg->latch_cut = true;
  cfg->sign_events = false;
  cfg->enroll_enabled = true;
  cfg->relay_mask = 0x0F; /* 판사 상자의 출력 1~4 = 칸 0~3 */
  cfg->enroll_thresh_bps = 50000;
  cfg->enroll_sustain_sec = 3;
  cfg->enroll_learn_sec = 86400; /* 하루 */
  cfg->enroll_scan_sec = 300;
}

static bool name_ok(const char *s) {
  size_t i, len;
  if (s == NULL) return false;
  len = strlen(s);
  if (len == 0 || len >= JC_NAME_MAX) return false;
  for (i = 0; i < len; i++) {
    const char ch = s[i];
    if (!((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_')) return false;
  }
  /* 숫자 한 글자 이름은 번호로 부르는 것과 헷갈리므로 막는다 */
  if (len == 1 && s[0] >= '0' && s[0] <= '9') return false;
  return true;
}

static uint32_t fnv1a(uint32_t h, const void *data, size_t len) {
  const uint8_t *p = (const uint8_t *)data;
  size_t i;
  for (i = 0; i < len; i++) {
    h ^= p[i];
    h *= 16777619u;
  }
  return h;
}

/* 저장소에서 읽은 등록 기기 한 대가 지금 목록과 부딪히지 않는가 */
static bool enrolled_ok(const jc_core_t *c, const jc_enrolled_t *e) {
  int i;
  if (memchr(e->name, '\0', sizeof e->name) == NULL || !name_ok(e->name)) return false;
  if (e->thresh_bps == 0 || e->sustain_sec == 0 || e->relay < -1 || e->relay >= JC_RELAY_MAX) return false;
  if (e->relay >= 0 && !(c->cfg.relay_mask & (1u << e->relay))) return false;
  if (mac_zero(e->mac) || mac_group(e->mac)) return false;
  for (i = 0; i < c->n_factory; i++) {
    const jc_device_cfg_t *d = &c->devtab[i];
    if (mac_eq(d->mac, e->mac) || strcmp(d->name, e->name) == 0) return false;
    if (e->relay >= 0 && d->relay == e->relay) return false;
  }
  for (i = 0; i < c->table.count; i++) {
    const jc_enrolled_t *o = &c->table.dev[i];
    if (mac_eq(o->mac, e->mac) || strcmp(o->name, e->name) == 0) return false;
    if (e->relay >= 0 && o->relay == e->relay) return false;
  }
  return true;
}

/* 칩 안 저장소에서 등록 목록을 읽는다. 기록할 메모가 있으면 돌려준다 */
static const char *load_table(jc_core_t *c) {
  jc_table_t t;
  int k, dropped = 0;
  if (c->hal.table_load == NULL) return NULL;
  memset(&t, 0, sizeof t);
  if (!c->hal.table_load(c->hal.ctx, &t)) return NULL; /* 아직 등록한 기기가 없다 */
  if (t.magic != JC_TABLE_MAGIC || t.count > JC_MAX_DEVICES || t.check != table_sum(&t)) {
    return "enrolled_table_bad"; /* 깨졌다. 등록 기기는 없는 것으로 (그 칸들은 꺼진 채로) */
  }
  memset(&c->table, 0, sizeof c->table);
  for (k = 0; k < t.count; k++) {
    if (c->n_factory + c->table.count >= JC_MAX_DEVICES || !enrolled_ok(c, &t.dev[k])) {
      dropped++; /* 새로 구운 펌웨어 목록과 부딪힌다 (같은 MAC, 이름, 칸) */
      continue;
    }
    c->table.dev[c->table.count++] = t.dev[k];
  }
  table_to_devtab(c);
  if (dropped > 0) {
    jc_table_t clean = c->table;
    (void)table_store(c, &clean);
    c->table = clean;
    return "enrolled_device_dropped";
  }
  return NULL;
}

int jc_init(jc_core_t *c, const jc_config_t *cfg, const jc_device_cfg_t *devices, uint8_t n,
            const jc_hal_t *hal, uint32_t now_ms) {
  jc_persist_t saved;
  uint32_t h;
  bool have_saved = false, latch_all;
  const char *table_note;
  int i, j, r;

  memset(c, 0, sizeof *c);
  if (cfg == NULL || hal == NULL || (devices == NULL && n > 0)) return JC_ERR_BAD_VALUE;
  if (n > JC_MAX_DEVICES) return JC_ERR_TOO_MANY;
  if (cfg->home_channel < JC_CH_MIN || cfg->home_channel > JC_CH_MAX) return JC_ERR_BAD_CHANNEL;
  if (cfg->approve_sec == 0 || cfg->request_timeout_sec == 0 || cfg->hunt_dwell_ms < 50 ||
      cfg->hunt_max_sweeps == 0) {
    return JC_ERR_BAD_VALUE;
  }
  if (cfg->enroll_enabled &&
      (cfg->enroll_thresh_bps == 0 || cfg->enroll_sustain_sec == 0 || cfg->enroll_scan_sec < 30)) {
    return JC_ERR_BAD_VALUE;
  }
  for (i = 0; i < n; i++) {
    const jc_device_cfg_t *d = &devices[i];
    if (!name_ok(d->name) || !name_ok(d->kind)) return JC_ERR_BAD_NAME;
    if (d->thresh_bps == 0 || d->sustain_sec == 0 || d->relay < -1 || d->relay > 7) return JC_ERR_BAD_VALUE;
    for (j = 0; j < i; j++) {
      if (strcmp(d->name, devices[j].name) == 0) return JC_ERR_DUP;
      if (mac_eq(d->mac, devices[j].mac)) return JC_ERR_DUP;
      if (d->relay >= 0 && d->relay == devices[j].relay) return JC_ERR_DUP;
    }
  }

  c->cfg = *cfg;
  for (i = 0; i < n; i++) c->devtab[i] = devices[i];
  c->dev = c->devtab;
  c->n_factory = n;
  c->n = n;
  c->hal = *hal;
  c->now_ms = now_ms;
  c->sec_start_ms = now_ms;
  c->last_tick_ms = now_ms;
  c->home_ch = cfg->home_channel;
  c->pending = -1;
  enroll_reset(c);

  /* 버튼으로 등록한 기기를 펌웨어 목록 뒤에 붙인다 */
  table_note = load_table(c);
  h = list_hash(c);
  c->table_hash = h;

  /* 저장된 값 읽기: 재부팅 횟수, 끊긴 기기 */
  if (c->hal.persist_load && c->hal.persist_load(c->hal.ctx, &saved) && saved.magic == JC_PERSIST_MAGIC) {
    have_saved = true;
  }
  c->persist.magic = JC_PERSIST_MAGIC;
  c->persist.table_hash = h;
  c->persist.boot_count = have_saved ? saved.boot_count + 1u : 1u;
  c->persist.cut_mask = (have_saved && cfg->latch_cut && saved.table_hash == h) ? saved.cut_mask : 0;
  /* 목록이 바뀌어 번호가 어긋났는데 끊긴 기기가 있었다: 어느 기기였는지 알 수 없으니 모두 끊은 채 시작 */
  latch_all = have_saved && cfg->latch_cut && saved.table_hash != h && saved.cut_mask != 0;

  c->started = true;
  set_radio(c, c->home_ch);
  print_hello(c);
  eventf(c, -1, "boot_channel_%u_guard_%s", (unsigned)c->home_ch, cfg->guard_enabled ? "on" : "off");
  if (table_note != NULL) event(c, -1, table_note);
  for (i = 0; i < c->n; i++) print_dev(c, i);

  /* 빈 칸은 꺼 둔다. 목록에 없는 기기에는 전원을 주지 않는다 */
  {
    const uint8_t used = used_relays(c);
    for (r = 0; r < JC_RELAY_MAX; r++) {
      if ((c->cfg.relay_mask & (1u << r)) && !(used & (1u << r))) relay_raw(c, r, false);
    }
  }

  for (i = 0; i < c->n; i++) {
    jc_dev_rt_t *rt = &c->rt[i];
    rt->grace_until_ms = now_ms + (uint32_t)cfg->boot_grace_sec * 1000u;
    rt->last_seen_ms = now_ms;
    if (c->persist.cut_mask & (1u << i)) {
      /* 재부팅 전에 끊겨 있던 기기는 버튼을 누르기 전까지 계속 끊어 둔다.
         (Pi 가 판사 칩을 재부팅시켜 전원을 되살리는 것을 막는다) */
      rt->state = JC_ST_CUT;
      rt->cut_at_ms = now_ms;
      set_power(c, i, false);
      event(c, i, "cut_latched_at_boot");
    } else if (latch_all && c->dev[i].relay >= 0) {
      rt->state = JC_ST_CUT;
      rt->cut_at_ms = now_ms;
      set_power(c, i, false);
      event(c, i, "cut_list_changed_at_boot");
    } else if (!have_saved && cfg->fail_closed_on_blank && c->dev[i].relay >= 0) {
      /* 저장된 상태가 없다: 처음 켰거나 누가 저장소를 지웠다. 어느 쪽인지 알 수 없으니
         끊은 채로 시작하고 사람이 버튼을 누르기를 기다린다. */
      rt->state = JC_ST_CUT;
      rt->cut_at_ms = now_ms;
      set_power(c, i, false);
      event(c, i, "cut_no_saved_state");
    } else {
      rt->state = JC_ST_NORMAL;
      set_power(c, i, true);
    }
  }
  save_persist(c);
  update_leds(c);
  return JC_OK;
}
