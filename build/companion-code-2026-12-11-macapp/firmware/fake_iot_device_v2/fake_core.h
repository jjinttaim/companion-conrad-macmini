/*
  가짜 감염 IoT 기기의 "무엇을 얼마나 보낼지" 부분.

  와이파이도 Arduino 도 모르는 순수한 계산만 여기 있습니다. 그래서 보드 없이 PC 에서 시험할 수 있습니다
  (firmware/host/test_fake.c, `make -C firmware/host test`). 스케치(fake_iot_device_v2.ino)는 이 파일이
  알려 주는 속도대로 의미 없는 바이트를 보내기만 합니다.

    fd_parse        시리얼로 받은 한 줄을 명령으로
    fd_rate_at      실행을 시작한 뒤 이만큼 지났을 때 보내야 할 속도 (쉬는 구간이면 0)
    fd_pacer_*      정한 속도를 넘지 않게 묶음을 내보내는 장부
    fd_is_private   받는 주소가 집 안 망(사설 주소)인지
*/
#ifndef FAKE_CORE_H
#define FAKE_CORE_H

#include <ctype.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define FD_MAX_RATE 400000u    /* 바이트/초 상한 (보드와 와이파이가 무리 없이 내는 범위) */
#define FD_MIN_RATE 100u
#define FD_MAX_BASE 50000u     /* 평소 송신량 상한 */
#define FD_MAX_SECONDS 3600u
#define FD_PACKET_MAX 1400u
#define FD_PACKET_MIN 64u
#define FD_LINE_MAX 95
#define FD_MAX_NEW 3           /* "처음 보는 서버" 역할 주소의 최대 개수 */

typedef enum { FD_IDLE = 0, FD_ATTACK, FD_SLOW, FD_BURST, FD_RAMP } fd_mode_t;
typedef enum { FD_TO_USUAL = 0, FD_TO_NEW, FD_TO_SPLIT } fd_target_t;
typedef enum {
  FD_CMD_EMPTY = 0, FD_CMD_RUN, FD_CMD_TARGET, FD_CMD_BASE, FD_CMD_STOP, FD_CMD_STATUS, FD_CMD_BAD
} fd_cmd_kind_t;

/* 한 번의 전송 */
typedef struct {
  fd_mode_t mode;
  uint32_t run_ms;      /* 전체 길이 */
  uint32_t rate_bps;    /* 보내는 속도. RAMP 에서는 다 늘린 뒤의 속도 */
  uint32_t on_ms;       /* BURST: 켜는 시간 */
  uint32_t off_ms;      /* BURST: 끄는 시간 */
  uint32_t start_bps;   /* RAMP: 시작 속도 */
  uint32_t ramp_ms;     /* RAMP: 늘리는 데 걸리는 시간 */
} fd_run_t;

typedef struct {
  fd_cmd_kind_t kind;
  fd_run_t run;         /* FD_CMD_RUN */
  fd_target_t target;   /* FD_CMD_TARGET */
  uint32_t base_bps;    /* FD_CMD_BASE */
  const char *usage;    /* FD_CMD_BAD: 보여 줄 사용법 */
} fd_cmd_t;

static const char *const FD_MODE_NAME[] = {"idle", "attack", "slow", "burst", "ramp"};
static const char *const FD_TARGET_NAME[] = {"usual", "new", "split"};
static const char FD_USAGE_ALL[] = "ATTACK|SLOW|BURST|RAMP|TARGET|BASE|STOP|STATUS";

static inline uint32_t fd_clamp(uint32_t v, uint32_t lo, uint32_t hi) {
  return v < lo ? lo : (v > hi ? hi : v);
}

/* 받는 주소가 집 안 망(사설 주소)인지. 아니면 이 기기는 아무것도 보내지 않는다. */
static inline bool fd_is_private(uint8_t a, uint8_t b) {
  if (a == 10) return true;
  if (a == 172 && b >= 16 && b <= 31) return true;
  if (a == 192 && b == 168) return true;
  return false;
}

/* 숫자만으로 된 낱말을 읽는다. 숫자가 아니면 false. 너무 큰 값은 uint32 의 끝으로 맞춘다. */
static inline bool fd_number(const char *tok, uint32_t *out) {
  uint64_t v = 0;
  const char *p = tok;
  if (*p == '\0') return false;
  for (; *p; p++) {
    if (*p < '0' || *p > '9') return false;
    v = v * 10u + (uint64_t)(*p - '0');
    if (v > 0xFFFFFFFFull) v = 0xFFFFFFFFull;
  }
  *out = (uint32_t)v;
  return true;
}

static inline fd_cmd_t fd_bad(const char *usage) {
  fd_cmd_t c;
  memset(&c, 0, sizeof c);
  c.kind = FD_CMD_BAD;
  c.usage = usage;
  return c;
}

/* 초를 밀리초로. 범위를 벗어나면 1초 ~ FD_MAX_SECONDS 로 맞춘다. */
static inline uint32_t fd_seconds_ms(uint32_t seconds) {
  return fd_clamp(seconds, 1u, FD_MAX_SECONDS) * 1000u;
}

/*
  한 줄을 명령으로 읽는다. 대소문자는 가리지 않는다. 빠진 숫자는 기본값, 숫자가 아닌 글자가 섞이면 틀린 명령이다
  (오타가 조용히 기본값으로 바뀌면 실험 기록이 어긋나기 때문).

    ATTACK [초] [바이트/초]                          기본 30초, 210000
    SLOW   [초] [바이트/초]                          기본 300초, 3000
    BURST  <켜는 ms> <끄는 ms> [초] [바이트/초]      기본 60초, 210000
    RAMP   <시작 바이트/초> <끝 바이트/초> <늘리는 초> [전체 초]   기본 전체 = 늘리는 초
    TARGET USUAL | NEW | SPLIT
    BASE   <바이트/초>                               0 이면 끔
    STOP
    STATUS
*/
static inline fd_cmd_t fd_parse(const char *line) {
  char buf[FD_LINE_MAX + 1];
  char *tok[6];
  uint32_t a[4] = {0, 0, 0, 0};
  int n = 0, i, nargs;
  size_t len = 0;
  char *p;
  fd_cmd_t c;

  memset(&c, 0, sizeof c);
  if (line == NULL) return c;
  while (line[len] != '\0' && len < (size_t)FD_LINE_MAX) {
    buf[len] = (char)toupper((unsigned char)line[len]);
    len++;
  }
  if (line[len] != '\0') return fd_bad(FD_USAGE_ALL);      /* 너무 긴 줄 */
  buf[len] = '\0';

  p = buf;
  while (*p != '\0') {
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') *p++ = '\0';
    if (*p == '\0') break;
    if (n >= 6) return fd_bad(FD_USAGE_ALL);                /* 낱말이 너무 많다 */
    tok[n++] = p;
    while (*p != '\0' && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n') p++;
  }
  if (n == 0) return c;                                     /* 빈 줄 */
  nargs = n - 1;

  if (strcmp(tok[0], "STOP") == 0) {
    if (nargs != 0) return fd_bad("STOP");
    c.kind = FD_CMD_STOP;
    return c;
  }
  if (strcmp(tok[0], "STATUS") == 0) {
    if (nargs != 0) return fd_bad("STATUS");
    c.kind = FD_CMD_STATUS;
    return c;
  }
  if (strcmp(tok[0], "TARGET") == 0) {
    static const char usage[] = "TARGET USUAL|NEW|SPLIT";
    if (nargs != 1) return fd_bad(usage);
    if (strcmp(tok[1], "USUAL") == 0) c.target = FD_TO_USUAL;
    else if (strcmp(tok[1], "NEW") == 0) c.target = FD_TO_NEW;
    else if (strcmp(tok[1], "SPLIT") == 0) c.target = FD_TO_SPLIT;
    else return fd_bad(usage);
    c.kind = FD_CMD_TARGET;
    return c;
  }

  /* 나머지는 숫자만 받는다 */
  if (nargs > 4) return fd_bad(FD_USAGE_ALL);
  for (i = 0; i < nargs; i++) {
    if (!fd_number(tok[i + 1], &a[i])) {
      if (strcmp(tok[0], "ATTACK") == 0) return fd_bad("ATTACK [seconds] [bytes_per_sec]");
      if (strcmp(tok[0], "SLOW") == 0) return fd_bad("SLOW [seconds] [bytes_per_sec]");
      if (strcmp(tok[0], "BURST") == 0) return fd_bad("BURST <on_ms> <off_ms> [seconds] [bytes_per_sec]");
      if (strcmp(tok[0], "RAMP") == 0) return fd_bad("RAMP <start_bytes_per_sec> <end_bytes_per_sec> <ramp_seconds> [total_seconds]");
      if (strcmp(tok[0], "BASE") == 0) return fd_bad("BASE <bytes_per_sec>");
      return fd_bad(FD_USAGE_ALL);
    }
  }

  if (strcmp(tok[0], "BASE") == 0) {
    if (nargs != 1) return fd_bad("BASE <bytes_per_sec>");
    c.kind = FD_CMD_BASE;
    c.base_bps = a[0] > FD_MAX_BASE ? FD_MAX_BASE : a[0];
    return c;
  }
  if (strcmp(tok[0], "ATTACK") == 0 || strcmp(tok[0], "SLOW") == 0) {
    const bool attack = tok[0][0] == 'A';
    if (nargs > 2) return fd_bad(attack ? "ATTACK [seconds] [bytes_per_sec]" : "SLOW [seconds] [bytes_per_sec]");
    c.kind = FD_CMD_RUN;
    c.run.mode = attack ? FD_ATTACK : FD_SLOW;
    c.run.run_ms = fd_seconds_ms(a[0] > 0 ? a[0] : (attack ? 30u : 300u));
    c.run.rate_bps = fd_clamp(a[1] > 0 ? a[1] : (attack ? 210000u : 3000u), FD_MIN_RATE, FD_MAX_RATE);
    return c;
  }
  if (strcmp(tok[0], "BURST") == 0) {
    static const char usage[] = "BURST <on_ms> <off_ms> [seconds] [bytes_per_sec]";
    if (nargs < 2 || a[0] == 0 || a[1] == 0) return fd_bad(usage);
    c.kind = FD_CMD_RUN;
    c.run.mode = FD_BURST;
    c.run.on_ms = fd_clamp(a[0], 1u, FD_MAX_SECONDS * 1000u);
    c.run.off_ms = fd_clamp(a[1], 1u, FD_MAX_SECONDS * 1000u);
    c.run.run_ms = fd_seconds_ms(a[2] > 0 ? a[2] : 60u);
    c.run.rate_bps = fd_clamp(a[3] > 0 ? a[3] : 210000u, FD_MIN_RATE, FD_MAX_RATE);
    return c;
  }
  if (strcmp(tok[0], "RAMP") == 0) {
    static const char usage[] = "RAMP <start_bytes_per_sec> <end_bytes_per_sec> <ramp_seconds> [total_seconds]";
    if (nargs < 3 || a[0] == 0 || a[1] == 0 || a[2] == 0) return fd_bad(usage);
    c.kind = FD_CMD_RUN;
    c.run.mode = FD_RAMP;
    c.run.start_bps = fd_clamp(a[0], FD_MIN_RATE, FD_MAX_RATE);
    c.run.rate_bps = fd_clamp(a[1], FD_MIN_RATE, FD_MAX_RATE);
    c.run.ramp_ms = fd_seconds_ms(a[2]);
    c.run.run_ms = fd_seconds_ms(a[3] > 0 ? a[3] : a[2]);
    return c;
  }
  return fd_bad(FD_USAGE_ALL);
}

/* 실행을 시작한 뒤 elapsed_ms 가 지났을 때 보내야 할 속도 (바이트/초). 끝났거나 쉬는 구간이면 0. */
static inline uint32_t fd_rate_at(const fd_run_t *r, uint32_t elapsed_ms) {
  if (r->mode == FD_IDLE || elapsed_ms >= r->run_ms) return 0;
  if (r->mode == FD_BURST) {
    const uint32_t period = r->on_ms + r->off_ms;
    if (period == 0) return r->rate_bps;
    return (elapsed_ms % period) < r->on_ms ? r->rate_bps : 0;
  }
  if (r->mode == FD_RAMP) {
    int64_t diff;
    if (r->ramp_ms == 0 || elapsed_ms >= r->ramp_ms) return r->rate_bps;
    diff = (int64_t)r->rate_bps - (int64_t)r->start_bps;
    return (uint32_t)((int64_t)r->start_bps + diff * (int64_t)elapsed_ms / (int64_t)r->ramp_ms);
  }
  return r->rate_bps;
}

/* 한 묶음의 크기: 초당 20묶음쯤 되게. 느린 속도에서는 작은 묶음으로 고르게 나간다. */
static inline uint32_t fd_packet_size(uint32_t rate_bps) {
  return fd_clamp(rate_bps / 20u, FD_PACKET_MIN, FD_PACKET_MAX);
}

/* 보낼 몫의 장부. 흐른 시간만큼 몫을 쌓고, 쌓인 만큼만 내보낸다. */
typedef struct {
  double budget;    /* 아직 보내지 않은 몫 (바이트) */
} fd_pacer_t;

static inline void fd_pacer_add(fd_pacer_t *p, uint32_t rate_bps, uint32_t dt_ms) {
  if (rate_bps == 0) {
    p->budget = 0;                                   /* 쉬는 구간에서는 몫을 남기지 않는다 */
    return;
  }
  p->budget += (double)rate_bps * (double)dt_ms / 1000.0;
  /* 와이파이가 막혀 4초치 넘게 밀린 몫은 버린다 (나중에 몰아서 보내지 않는다) */
  if (p->budget > 4.0 * (double)rate_bps) p->budget = 0;
}

static inline bool fd_pacer_take(fd_pacer_t *p, uint32_t packet) {
  if (p->budget < (double)packet) return false;
  p->budget -= (double)packet;
  return true;
}

#endif /* FAKE_CORE_H */
