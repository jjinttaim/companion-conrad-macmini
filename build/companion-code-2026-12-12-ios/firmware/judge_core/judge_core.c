/*
  CompAnIon 판사 칩 핵심 로직 v0.3. 설명은 judge_core.h 맨 위에 있습니다.

  읽는 순서 추천:
    eval_second()  1초마다 하는 판정 (가장 중요한 규칙)
    jc_on_raw_frame()  전파에서 받은 프레임 세기
    jc_on_serial_line()  Pi 가 보낼 수 있는 명령 (CUT, REQ, STATUS 뿐)
    jc_button_short()  사람의 승인과 복구
    hunt_*()  채널 바꾸기 공격 대응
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
#define JC_LONG_PRESS_MS 2000u
#define JC_DEBOUNCE_MS 50u
#define JC_RELAY_FAULT_SEC 10     /* 끊은 뒤에도 이 시간 넘게 송신이 보이면 릴레이 고장 알림 */
#define JC_MOVED_SHOW_SEC 60      /* 채널이 바뀐 뒤 경고 LED 를 켜 두는 시간 */
#define JC_IGNORED_PER_SEC 3      /* 1초에 ignored_command 를 이만큼만 기록 */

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

static void event(jc_core_t *c, int dev, const char *what) {
  char buf[JC_LINE_MAX];
  snprintf(buf, sizeof buf, "EVENT,%lu,%s,%s", (unsigned long)c->now_ms,
           dev >= 0 ? c->dev[dev].name : "-", what);
  out(c, buf);
  if (c->cfg.sign_events && c->hal.sign) sign_line(c, buf);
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
    for (i = 0; i < c->n; i++) event(c, i, STATE_NAME[c->rt[i].state]);
    print_radio(c);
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
    const int i = find_mac(c, a2);
    bool foreign = false, to_home = false;
    if (i < 0) return;
    if (c->cfg.ap_watch && to_ds && !from_ds) {
      /* To DS 프레임의 addr1 은 상대 공유기(BSSID). 우리 공유기가 아니면 "남의 공유기" */
      to_home = mac_eq(a1, c->cfg.ap_bssid);
      foreign = !to_home;
    }
    lock(c);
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
  /* 버튼 LED: 빠르게 = 차단됨(누르면 복구), 느리게 = 승인 대기, 켜짐 = 승인 중 */
  if (cut) set_led(c, JC_LED_BUTTON, JC_LED_FAST);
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

int jc_init(jc_core_t *c, const jc_config_t *cfg, const jc_device_cfg_t *devices, uint8_t n,
            const jc_hal_t *hal, uint32_t now_ms) {
  jc_persist_t saved;
  uint32_t h = 2166136261u;
  bool have_saved = false;
  int i, j;

  memset(c, 0, sizeof *c);
  if (cfg == NULL || devices == NULL || hal == NULL) return JC_ERR_BAD_VALUE;
  if (n == 0 || n > JC_MAX_DEVICES) return JC_ERR_TOO_MANY;
  if (cfg->home_channel < JC_CH_MIN || cfg->home_channel > JC_CH_MAX) return JC_ERR_BAD_CHANNEL;
  if (cfg->approve_sec == 0 || cfg->request_timeout_sec == 0 || cfg->hunt_dwell_ms < 50 ||
      cfg->hunt_max_sweeps == 0) {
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
    h = fnv1a(h, d->name, strlen(d->name));
    h = fnv1a(h, d->mac, 6);
    h = fnv1a(h, &d->relay, 1);
  }

  c->cfg = *cfg;
  c->dev = devices;
  c->n = n;
  c->hal = *hal;
  c->now_ms = now_ms;
  c->sec_start_ms = now_ms;
  c->last_tick_ms = now_ms;
  c->home_ch = cfg->home_channel;
  c->pending = -1;
  c->table_hash = h;

  /* 저장된 값 읽기: 재부팅 횟수, 끊긴 기기 */
  if (c->hal.persist_load && c->hal.persist_load(c->hal.ctx, &saved) && saved.magic == JC_PERSIST_MAGIC) {
    have_saved = true;
  }
  c->persist.magic = JC_PERSIST_MAGIC;
  c->persist.table_hash = h;
  c->persist.boot_count = have_saved ? saved.boot_count + 1u : 1u;
  c->persist.cut_mask = (have_saved && cfg->latch_cut && saved.table_hash == h) ? saved.cut_mask : 0;

  c->started = true;
  set_radio(c, c->home_ch);
  print_hello(c);
  eventf(c, -1, "boot_channel_%u_guard_%s", (unsigned)c->home_ch, cfg->guard_enabled ? "on" : "off");

  for (i = 0; i < n; i++) {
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
    } else if (!have_saved && cfg->fail_closed_on_blank && devices[i].relay >= 0) {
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
