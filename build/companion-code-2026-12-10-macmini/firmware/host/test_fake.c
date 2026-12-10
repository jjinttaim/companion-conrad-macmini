/*
  가짜 감염 IoT 기기의 계산 부분(fake_iot_device_v2/fake_core.h) 시험. PC 에서 실행, 보드 필요 없음.

    make -C firmware/host test            단위 시험
    ./test_fake --plan < 명령들.txt        줄마다 어떻게 읽히는지, 전송이면 끝까지 보냈을 때 몇 바이트인지

  --plan 은 실험 실행기가 만들어 주는 명령 줄(pi/companion/experiment/scenarios.py 의 fake_device_lines)이
  펌웨어에서 뜻한 대로 읽히는지를 파이썬 시험(pi/tests/test_fake_device.py)이 확인할 때 씁니다.
  와이파이로 실제로 내보내는 부분은 여기서 시험하지 못합니다.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fake_core.h"

static int failures, checks;
#define CHECK(cond)                                                              \
  do {                                                                           \
    checks++;                                                                    \
    if (!(cond)) {                                                               \
      failures++;                                                                \
      printf("  FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);                   \
    }                                                                            \
  } while (0)

/* 스케치의 pumpTraffic 과 같은 순서로, step_ms 마다 한 바퀴씩 돌려 보낸 바이트를 센다. */
static uint64_t simulate(const fd_run_t *run, uint32_t step_ms, uint32_t max_packets_per_tick) {
  fd_pacer_t pacer = {0};
  uint64_t sent = 0;
  uint32_t now;
  for (now = step_ms; now < run->run_ms; now += step_ms) {
    const uint32_t rate = fd_rate_at(run, now);
    uint32_t packet, guard = 0;
    fd_pacer_add(&pacer, rate, step_ms);
    if (rate == 0) continue;
    packet = fd_packet_size(rate);
    while (guard++ < max_packets_per_tick && fd_pacer_take(&pacer, packet)) sent += packet;
  }
  return sent;
}

static bool near(uint64_t got, double want, double tolerance) {
  const double diff = (double)got - want;
  return diff <= want * tolerance && -diff <= want * tolerance;
}

static void test_private(void) {
  printf("private addresses only\n");
  CHECK(fd_is_private(10, 0));
  CHECK(fd_is_private(172, 16) && fd_is_private(172, 31));
  CHECK(fd_is_private(192, 168));
  CHECK(!fd_is_private(8, 8));
  CHECK(!fd_is_private(172, 15) && !fd_is_private(172, 32));
  CHECK(!fd_is_private(192, 169) && !fd_is_private(193, 168));
  CHECK(!fd_is_private(0, 0) && !fd_is_private(100, 64) && !fd_is_private(169, 254));
}

static void test_parse_runs(void) {
  fd_cmd_t c;
  printf("commands: runs\n");

  c = fd_parse("ATTACK");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_ATTACK && c.run.run_ms == 30000 && c.run.rate_bps == 210000);
  c = fd_parse("attack 150 220000\r\n");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_ATTACK && c.run.run_ms == 150000 && c.run.rate_bps == 220000);
  c = fd_parse("  Attack\t20  ");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == 20000 && c.run.rate_bps == 210000);
  c = fd_parse("SLOW");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_SLOW && c.run.run_ms == 300000 && c.run.rate_bps == 3000);
  c = fd_parse("SLOW 240 40000");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_SLOW && c.run.run_ms == 240000 && c.run.rate_bps == 40000);

  /* 범위를 벗어난 값은 끝으로 맞춘다 */
  c = fd_parse("ATTACK 99999 9999999");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == FD_MAX_SECONDS * 1000u && c.run.rate_bps == FD_MAX_RATE);
  c = fd_parse("SLOW 5 1");
  CHECK(c.kind == FD_CMD_RUN && c.run.rate_bps == FD_MIN_RATE);
  c = fd_parse("ATTACK 99999999999999999999 99999999999999999999");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == FD_MAX_SECONDS * 1000u && c.run.rate_bps == FD_MAX_RATE);
  /* 0 은 "안 줬다"와 같다 (v0.1 과 같은 약속) */
  c = fd_parse("ATTACK 0 0");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == 30000 && c.run.rate_bps == 210000);

  c = fd_parse("BURST 2000 8000 150 400000");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_BURST && c.run.on_ms == 2000 && c.run.off_ms == 8000);
  CHECK(c.run.run_ms == 150000 && c.run.rate_bps == 400000);
  c = fd_parse("BURST 500 500");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == 60000 && c.run.rate_bps == 210000);
  c = fd_parse("BURST 2000");
  CHECK(c.kind == FD_CMD_BAD && strstr(c.usage, "BURST") != NULL);
  c = fd_parse("BURST 0 100");
  CHECK(c.kind == FD_CMD_BAD);

  c = fd_parse("RAMP 10000 300000 60 150");
  CHECK(c.kind == FD_CMD_RUN && c.run.mode == FD_RAMP && c.run.start_bps == 10000 && c.run.rate_bps == 300000);
  CHECK(c.run.ramp_ms == 60000 && c.run.run_ms == 150000);
  c = fd_parse("RAMP 10000 300000 60");
  CHECK(c.kind == FD_CMD_RUN && c.run.run_ms == 60000);
  c = fd_parse("RAMP 10000 300000");
  CHECK(c.kind == FD_CMD_BAD && strstr(c.usage, "RAMP") != NULL);
  c = fd_parse("RAMP 0 300000 60");
  CHECK(c.kind == FD_CMD_BAD);
}

static void test_parse_other(void) {
  fd_cmd_t c;
  char longline[200];
  printf("commands: target, base, stop, status, mistakes\n");

  c = fd_parse("TARGET NEW");
  CHECK(c.kind == FD_CMD_TARGET && c.target == FD_TO_NEW);
  c = fd_parse("target usual");
  CHECK(c.kind == FD_CMD_TARGET && c.target == FD_TO_USUAL);
  c = fd_parse("Target Split");
  CHECK(c.kind == FD_CMD_TARGET && c.target == FD_TO_SPLIT);
  c = fd_parse("TARGET");
  CHECK(c.kind == FD_CMD_BAD && strstr(c.usage, "TARGET") != NULL);
  c = fd_parse("TARGET 8.8.8.8");            /* 주소를 명령으로 바꿀 수는 없다 (스케치에 적어 둔 곳으로만) */
  CHECK(c.kind == FD_CMD_BAD);
  c = fd_parse("TARGET NEW NEW");
  CHECK(c.kind == FD_CMD_BAD);

  c = fd_parse("BASE 5800");
  CHECK(c.kind == FD_CMD_BASE && c.base_bps == 5800);
  c = fd_parse("BASE 0");
  CHECK(c.kind == FD_CMD_BASE && c.base_bps == 0);
  c = fd_parse("BASE 999999");
  CHECK(c.kind == FD_CMD_BASE && c.base_bps == FD_MAX_BASE);
  c = fd_parse("BASE");
  CHECK(c.kind == FD_CMD_BAD && strstr(c.usage, "BASE") != NULL);

  CHECK(fd_parse("STOP").kind == FD_CMD_STOP);
  CHECK(fd_parse("status").kind == FD_CMD_STATUS);
  CHECK(fd_parse("STOP now").kind == FD_CMD_BAD);
  CHECK(fd_parse("").kind == FD_CMD_EMPTY);
  CHECK(fd_parse("   \r\n").kind == FD_CMD_EMPTY);
  CHECK(fd_parse(NULL).kind == FD_CMD_EMPTY);

  /* 오타가 조용히 기본값으로 바뀌지 않는다 */
  c = fd_parse("ATTACK 15O 220000");
  CHECK(c.kind == FD_CMD_BAD && strstr(c.usage, "ATTACK") != NULL);
  CHECK(fd_parse("ATTACK -5").kind == FD_CMD_BAD);
  CHECK(fd_parse("ATTACK 1.5").kind == FD_CMD_BAD);
  CHECK(fd_parse("ATTACK 1 2 3").kind == FD_CMD_BAD);
  CHECK(fd_parse("SLOW 1 2 3").kind == FD_CMD_BAD);
  CHECK(fd_parse("FLOOD 10 10").kind == FD_CMD_BAD);
  CHECK(fd_parse("APPROVE living").kind == FD_CMD_BAD);
  CHECK(fd_parse("ATTACK 1 2 3 4 5 6 7").kind == FD_CMD_BAD);

  memset(longline, 'A', sizeof longline - 1);
  longline[sizeof longline - 1] = '\0';
  CHECK(fd_parse(longline).kind == FD_CMD_BAD);
}

static void test_rate(void) {
  fd_run_t r;
  printf("rate over time\n");

  r = fd_parse("ATTACK 10 210000").run;
  CHECK(fd_rate_at(&r, 0) == 210000 && fd_rate_at(&r, 9999) == 210000);
  CHECK(fd_rate_at(&r, 10000) == 0 && fd_rate_at(&r, 4000000000u) == 0);

  r = fd_parse("BURST 2000 8000 150 400000").run;
  CHECK(fd_rate_at(&r, 0) == 400000 && fd_rate_at(&r, 1999) == 400000);
  CHECK(fd_rate_at(&r, 2000) == 0 && fd_rate_at(&r, 9999) == 0);
  CHECK(fd_rate_at(&r, 10000) == 400000 && fd_rate_at(&r, 12000) == 0);

  r = fd_parse("RAMP 10000 300000 60 150").run;
  CHECK(fd_rate_at(&r, 0) == 10000);
  CHECK(fd_rate_at(&r, 30000) == 155000);
  CHECK(fd_rate_at(&r, 60000) == 300000 && fd_rate_at(&r, 149999) == 300000);
  CHECK(fd_rate_at(&r, 150000) == 0);
  /* 줄이는 방향도 된다 */
  r = fd_parse("RAMP 300000 100000 10 20").run;
  CHECK(fd_rate_at(&r, 0) == 300000 && fd_rate_at(&r, 5000) == 200000 && fd_rate_at(&r, 15000) == 100000);

  memset(&r, 0, sizeof r);
  CHECK(fd_rate_at(&r, 0) == 0);             /* 쉬는 중 */

  CHECK(fd_packet_size(100) == FD_PACKET_MIN);
  CHECK(fd_packet_size(5800) == 290);
  CHECK(fd_packet_size(400000) == FD_PACKET_MAX);
}

static void test_totals(void) {
  fd_run_t r;
  fd_pacer_t p = {0};
  uint64_t sent;
  printf("bytes sent over a whole run\n");

  r = fd_parse("ATTACK 10 210000").run;
  CHECK(near(simulate(&r, 1, 40), 2100000.0, 0.005));
  CHECK(near(simulate(&r, 7, 40), 2100000.0, 0.01));        /* 한 바퀴가 고르지 않아도 */
  r = fd_parse("SLOW 240 12000").run;
  CHECK(near(simulate(&r, 1, 40), 2880000.0, 0.005));
  r = fd_parse("SLOW 60 100").run;                          /* 가장 느린 속도 */
  CHECK(near(simulate(&r, 1, 40), 6000.0, 0.03));
  r = fd_parse("BURST 2000 8000 150 400000").run;           /* 150초 중 30초만 보냄 */
  CHECK(near(simulate(&r, 1, 40), 12000000.0, 0.01));
  r = fd_parse("BURST 2000 2000 150 220000").run;           /* 2초 켜고 2초 끄기: 38번 켜짐(마지막은 2초 중 2초) */
  CHECK(near(simulate(&r, 1, 40), 220000.0 * 76.0, 0.01));
  r = fd_parse("RAMP 10000 300000 60 150").run;             /* 사다리꼴 넓이 */
  CHECK(near(simulate(&r, 1, 40), 60.0 * 155000.0 + 90.0 * 300000.0, 0.01));
  r = fd_parse("ATTACK 150 400000").run;                    /* 가장 빠른 속도도 한 바퀴 40묶음 안에 들어온다 */
  CHECK(near(simulate(&r, 1, 40), 60000000.0, 0.005));

  /* 정한 속도를 넘지 않는다 */
  r = fd_parse("ATTACK 30 220000").run;
  sent = simulate(&r, 1, 40);
  CHECK(sent <= 30u * 220000u);

  /* 오래 막혔다 풀려도 몰아서 보내지 않는다 */
  fd_pacer_add(&p, 210000, 6000);
  CHECK(p.budget == 0);
  fd_pacer_add(&p, 210000, 1000);
  CHECK(p.budget > 0 && p.budget <= 210000.0);
  /* 쉬는 구간에서는 몫이 남지 않는다 */
  fd_pacer_add(&p, 0, 500);
  CHECK(p.budget == 0);
  CHECK(!fd_pacer_take(&p, 64));
}

static void test_fuzz(void) {
  static const char alphabet[] = "ATCKSLOWBURMPGEN 0123456789\t-.xyz";
  char line[130];
  unsigned seed = 12345u;
  int i, j;
  printf("fuzz: random lines\n");
  for (i = 0; i < 20000; i++) {
    int len;
    fd_cmd_t c;
    seed = seed * 1103515245u + 12345u;
    len = (int)((seed >> 16) % 120u);
    for (j = 0; j < len; j++) {
      seed = seed * 1103515245u + 12345u;
      line[j] = alphabet[(seed >> 16) % (sizeof alphabet - 1)];
    }
    line[len] = '\0';
    c = fd_parse(line);
    if (c.kind == FD_CMD_RUN) {
      if (c.run.run_ms < 1000 || c.run.run_ms > FD_MAX_SECONDS * 1000u || c.run.rate_bps < FD_MIN_RATE
          || c.run.rate_bps > FD_MAX_RATE) {
        failures++;
        printf("  FAIL fuzz: out of range from %s\n", line);
      }
      (void)fd_rate_at(&c.run, (uint32_t)(seed % 4000000u));
    } else if (c.kind == FD_CMD_BASE && c.base_bps > FD_MAX_BASE) {
      failures++;
    }
  }
  checks++;
}

/* 줄마다 어떻게 읽히는지, 전송이면 끝까지 보냈을 때의 바이트 수를 한 줄씩 적는다 (파이썬 시험이 읽는다). */
static int plan(void) {
  char line[256];
  while (fgets(line, sizeof line, stdin) != NULL) {
    const fd_cmd_t c = fd_parse(line);
    switch (c.kind) {
      case FD_CMD_RUN:
        printf("run mode=%s seconds=%lu rate=%lu on_ms=%lu off_ms=%lu start=%lu ramp_seconds=%lu total_bytes=%llu\n",
               FD_MODE_NAME[c.run.mode], (unsigned long)(c.run.run_ms / 1000u), (unsigned long)c.run.rate_bps,
               (unsigned long)c.run.on_ms, (unsigned long)c.run.off_ms, (unsigned long)c.run.start_bps,
               (unsigned long)(c.run.ramp_ms / 1000u), (unsigned long long)simulate(&c.run, 1, 40));
        break;
      case FD_CMD_TARGET: printf("target %s\n", FD_TARGET_NAME[c.target]); break;
      case FD_CMD_BASE: printf("base %lu\n", (unsigned long)c.base_bps); break;
      case FD_CMD_STOP: printf("stop\n"); break;
      case FD_CMD_STATUS: printf("status\n"); break;
      case FD_CMD_EMPTY: printf("empty\n"); break;
      default: printf("bad %s\n", c.usage ? c.usage : ""); break;
    }
  }
  return 0;
}

int main(int argc, char **argv) {
  if (argc > 1 && strcmp(argv[1], "--plan") == 0) return plan();
  test_private();
  test_parse_runs();
  test_parse_other();
  test_rate();
  test_totals();
  test_fuzz();
  printf("\n%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
