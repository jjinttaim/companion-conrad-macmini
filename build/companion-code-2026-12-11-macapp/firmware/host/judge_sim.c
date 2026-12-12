/*
  판사 칩 PC 시뮬레이터.

  보드에 올라가는 judge_core.c 를 그대로 컴파일해서, 표준입출력으로 진짜 판사 칩과 같은
  시리얼 프로토콜을 주고받습니다. 전파는 아주 단순한 "공중 모형"으로 흉내 냅니다:
  기기와 공유기가 어느 채널에서 얼마나 내보내는지를 정해 두면, 판사 라디오가 그 채널에
  맞춰져 있을 때만 프레임이 들립니다.

  입력 한 줄 (! 로 시작하는 줄은 시뮬레이터 전용이고, 진짜 칩에는 없습니다)
    !t <ms>                         시간을 흘려보낸다 (10ms 단위로 판사를 돌림)
    !air <기기> <bps> [채널] [bssid] 기기가 초당 bps 바이트를 계속 내보내게 한다 (0 = 조용)
    !ap <채널|off> [간격ms] [csa]    공유기 비컨. csa 를 주면 "곧 그 채널로 옮긴다"는 예고를 싣는다
    !leak <0|1>                     옆 채널 신호가 새어 들리는 상황 흉내
    !stuck <0|1>                    릴레이 고장 흉내 (끊어도 기기가 계속 켜져 있음)
    !btn short|long                 버튼 동작 (디바운스 건너뜀)
    !level <0|1>                    버튼 핀 값 (디바운스 포함)
    !hold <ms>                      버튼을 ms 동안 눌렀다 뗀다 (5000 = 새 기기 등록, 10000 = 없어진 기기 빼기)
    !sta <MAC> <bps> [칸] [켜지는ms] 목록에 없는 기기를 공중에 둔다. 칸(0~7)에 꽂으면 그 칸의 전원을 따르고,
                                    전원이 들어오면 켜지는ms 뒤 우리 공유기에 접속(인증, 연결, 열쇠 교환)한 다음
                                    초당 bps 바이트를 보낸다. 칸 -1(기본) = 따로 전원을 받고 이미 접속해 있음
    !sta <MAC> off|on               그 기기를 뽑는다 / 다시 꽂는다
    !raw <hex>                      프레임 바이트를 그대로 넣는다
    !reboot                         칩 재부팅 (저장된 값은 유지)
    !wipe                           저장된 값과 등록 목록을 지운다 (누가 다운로드 모드로 저장소를 지운 상황)
    !quit
    그 밖의 줄                       Pi 가 보낸 시리얼 한 줄로 처리 (CUT, REQ, STATUS ...)

  출력
    판사 칩이 내보내는 줄 그대로 (HELLO, DEV, STAT, RADIO, EVENT, ENROLL, NEWDEV, SIG)
    #RELAY,<릴레이>,<0|1>   #LED,<번호>,<모드>   #CH,<채널>   시뮬레이터가 알려 주는 보드 동작
    #OK                    명령 하나를 다 처리했다는 표시

  빌드:  make -C firmware/host
*/
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "judge_core.h"

#ifdef JC_SIM_OPENSSL
#include <openssl/bn.h>
#include <openssl/ec.h>
#include <openssl/ecdsa.h>
#include <openssl/evp.h>
#include <openssl/obj_mac.h>
#include <openssl/pem.h>
#endif

#define STEP_MS 10u
#define MAX_TX 8
#define MAX_STA 8

typedef struct {
  bool used;
  uint8_t mac[6];  /* 목록 기기의 MAC (등록과 빼기로 번호가 바뀌어도 따라가도록) */
  uint32_t bps;
  uint8_t ch;      /* 0 = 공유기와 같은 채널 */
  uint8_t bssid[6];
  bool custom_bssid;
  double credit;
} tx_t;

/* 목록에 없는 기기 (등록 후보). 등록된 뒤에도 같은 모형으로 계속 말한다 */
typedef struct {
  bool used;
  uint8_t mac[6];
  int relay;        /* 꽂힌 칸. -1 = 따로 전원 */
  bool plugged, on, joined;
  uint32_t boot_ms, ready_at;
  uint32_t bps;
  double credit;
} sta_t;

static jc_core_t core;
static jc_config_t cfg;
static jc_device_cfg_t devs[JC_MAX_DEVICES];
static char dev_names[JC_MAX_DEVICES][JC_NAME_MAX];
static char dev_kinds[JC_MAX_DEVICES][JC_NAME_MAX];
static uint8_t ndev;
static jc_hal_t hal;

static uint32_t now_ms = 1000;
static uint8_t radio_ch;
static tx_t tx[MAX_TX];
static sta_t sta[MAX_STA];
static uint8_t ap_ch;             /* 0 = 꺼짐 */
static uint32_t ap_interval = 102;
static uint8_t ap_csa;
static uint32_t ap_next_ms;
static bool leak;
static bool relay_state[8];       /* 릴레이별 전원 상태 */
static bool relay_stuck;          /* 릴레이가 안 풀리는 고장 흉내: 끊어도 기기가 계속 켜져 있음 */
static bool btn_level;
static jc_persist_t stored;
static bool have_stored;
static jc_table_t table_mem;
static bool have_table, no_table;
static const char *state_file;
static const char *table_file;
static const char *key_file;

/* ---------------- 보드 역할 (HAL) ---------------- */

static void h_relay(void *ctx, int relay, bool on) {
  (void)ctx;
  if (relay >= 0 && relay < 8) relay_state[relay] = on;
  printf("#RELAY,%d,%d\n", relay, on ? 1 : 0);
}
static void h_led(void *ctx, int led, jc_led_mode_t mode) {
  (void)ctx;
  printf("#LED,%d,%d\n", led, (int)mode);
}
static void h_line(void *ctx, const char *line) {
  (void)ctx;
  puts(line);
}
static void h_channel(void *ctx, uint8_t ch) {
  (void)ctx;
  radio_ch = ch;
  printf("#CH,%u\n", (unsigned)ch);
}
static bool h_load(void *ctx, jc_persist_t *out) {
  (void)ctx;
  if (state_file) {
    FILE *f = fopen(state_file, "rb");
    if (f) {
      have_stored = fread(&stored, sizeof stored, 1, f) == 1;
      fclose(f);
    }
  }
  if (!have_stored) return false;
  *out = stored;
  return true;
}
static void h_save(void *ctx, const jc_persist_t *in) {
  (void)ctx;
  stored = *in;
  have_stored = true;
  if (state_file) {
    FILE *f = fopen(state_file, "wb");
    if (f) {
      fwrite(&stored, sizeof stored, 1, f);
      fclose(f);
    }
  }
}

static bool h_table_load(void *ctx, jc_table_t *out) {
  (void)ctx;
  if (table_file) {
    FILE *f = fopen(table_file, "rb");
    if (f) {
      have_table = fread(&table_mem, sizeof table_mem, 1, f) == 1;
      fclose(f);
    }
  }
  if (!have_table) return false;
  *out = table_mem;
  return true;
}
static bool h_table_save(void *ctx, const jc_table_t *in) {
  (void)ctx;
  table_mem = *in;
  have_table = true;
  if (table_file) {
    FILE *f = fopen(table_file, "wb");
    if (!f) return false;
    if (fwrite(&table_mem, sizeof table_mem, 1, f) != 1) {
      fclose(f);
      return false;
    }
    fclose(f);
  }
  return true;
}

#ifdef JC_SIM_OPENSSL
static EVP_PKEY *sign_key;
/* 시험용 소프트웨어 키로 서명한다. 진짜 보드에서는 ATECC608 이나 칩 안의 키가 이 일을 한다. */
static bool h_sign(void *ctx, const uint8_t digest[32], uint8_t sig[64]) {
  EVP_PKEY_CTX *pctx;
  unsigned char der[80];
  size_t derlen = sizeof der;
  const unsigned char *p = der;
  ECDSA_SIG *es;
  const BIGNUM *r, *s;
  bool ok = false;
  (void)ctx;
  if (!sign_key) return false;
  pctx = EVP_PKEY_CTX_new(sign_key, NULL);
  if (!pctx) return false;
  if (EVP_PKEY_sign_init(pctx) == 1 && EVP_PKEY_sign(pctx, der, &derlen, digest, 32) == 1) {
    es = d2i_ECDSA_SIG(NULL, &p, (long)derlen);
    if (es) {
      ECDSA_SIG_get0(es, &r, &s);
      if (BN_bn2binpad(r, sig, 32) == 32 && BN_bn2binpad(s, sig + 32, 32) == 32) ok = true;
      ECDSA_SIG_free(es);
    }
  }
  EVP_PKEY_CTX_free(pctx);
  return ok;
}
static void load_key(void) {
  FILE *f;
  if (!key_file) return;
  f = fopen(key_file, "r");
  if (!f) {
    fprintf(stderr, "judge_sim: cannot open the key file: %s\n", key_file);
    exit(2);
  }
  sign_key = PEM_read_PrivateKey(f, NULL, NULL, NULL);
  fclose(f);
  if (!sign_key) {
    fprintf(stderr, "judge_sim: cannot read the key file\n");
    exit(2);
  }
}
#endif

/* ---------------- 공중 모형 ---------------- */

static bool hears(uint8_t on_ch) {
  if (on_ch == 0) return false;
  if (radio_ch == on_ch) return true;
  if (leak && (radio_ch + 1 == on_ch || on_ch + 1 == radio_ch)) return true;
  return false;
}

static int core_find_mac(const uint8_t *mac) {
  int i;
  for (i = 0; i < core.n; i++) {
    if (memcmp(core.dev[i].mac, mac, 6) == 0) return i;
  }
  return -1;
}

static void data_frame(const uint8_t *mac, const uint8_t *bssid, uint8_t ch, uint16_t len) {
  uint8_t f[24];
  if (!hears(ch)) return;
  memset(f, 0, sizeof f);
  f[0] = 0x88; /* QoS 데이터 */
  f[1] = 0x01; /* To DS */
  memcpy(f + 4, bssid, 6);
  memcpy(f + 10, mac, 6);
  memcpy(f + 16, bssid, 6);
  /* 진짜 칩의 수신 정보는 "라디오가 맞춰진 채널"을 알려 준다 */
  jc_on_raw_frame(&core, f, sizeof f, len, -48, false, false, radio_ch);
}

static void send_data(const tx_t *t, uint16_t len) {
  const uint8_t ch = t->ch ? t->ch : ap_ch;
  const uint8_t *bssid = t->custom_bssid ? t->bssid : cfg.ap_bssid;
  const int i = core_find_mac(t->mac);
  const int relay = i >= 0 ? core.dev[i].relay : -1;
  if (relay >= 0 && !relay_state[relay] && !relay_stuck) return; /* 전원이 끊긴 기기는 조용하다 */
  data_frame(t->mac, bssid, ch, len);
}

/* 기기가 우리 공유기에 접속하는 순간: 인증, 연결 요청, 열쇠 교환(EAPOL) */
static void send_join(const uint8_t *mac) {
  static const uint8_t LLC_EAPOL[8] = {0xAA, 0xAA, 0x03, 0x00, 0x00, 0x00, 0x88, 0x8E};
  uint8_t f[40];
  int k;
  if (!hears(ap_ch)) return;
  for (k = 0; k < 3; k++) {
    memset(f, 0, sizeof f);
    f[0] = k == 0 ? 0xB0 : (k == 1 ? 0x00 : 0x08);
    if (k == 2) f[1] = 0x01;
    memcpy(f + 4, cfg.ap_bssid, 6);
    memcpy(f + 10, mac, 6);
    memcpy(f + 16, cfg.ap_bssid, 6);
    if (k == 2) memcpy(f + 24, LLC_EAPOL, sizeof LLC_EAPOL);
    jc_on_raw_frame(&core, f, k == 2 ? 40 : 30, k == 2 ? 140 : 60, -50, false, false, radio_ch);
  }
}

static void step_stations(void) {
  int k;
  for (k = 0; k < MAX_STA; k++) {
    sta_t *x = &sta[k];
    const bool power = x->used && x->plugged && (x->relay < 0 || relay_state[x->relay] || relay_stuck);
    uint16_t flen;
    if (!power) {
      x->on = false;
      x->joined = false;
      continue;
    }
    if (!x->on) {
      x->on = true;
      x->joined = false;
      x->ready_at = now_ms + x->boot_ms;
      continue;
    }
    if (!x->joined) {
      if ((int32_t)(now_ms - x->ready_at) >= 0) {
        send_join(x->mac);
        x->joined = true;
        x->credit = 0;
      }
      continue;
    }
    if (x->bps == 0) continue;
    flen = x->bps >= 20000 ? 1200 : (x->bps >= 2000 ? 400 : 100);
    x->credit += (double)x->bps * STEP_MS / 1000.0;
    while (x->credit >= flen) {
      x->credit -= flen;
      data_frame(x->mac, cfg.ap_bssid, ap_ch, flen);
    }
  }
}

static void send_beacon(void) {
  uint8_t f[80];
  size_t n = 0;
  if (!hears(ap_ch)) return;
  memset(f, 0, sizeof f);
  f[0] = 0x80;
  memset(f + 4, 0xFF, 6);
  memcpy(f + 10, cfg.ap_bssid, 6);
  memcpy(f + 16, cfg.ap_bssid, 6);
  n = 24 + 12;
  f[n++] = 0; f[n++] = 4; memcpy(f + n, "team", 4); n += 4;   /* SSID */
  f[n++] = 3; f[n++] = 1; f[n++] = ap_ch;                     /* 실제 채널 */
  if (ap_csa) { f[n++] = 37; f[n++] = 3; f[n++] = 0; f[n++] = ap_csa; f[n++] = 3; }
  jc_on_raw_frame(&core, f, (uint16_t)n, (uint16_t)(n + 4), -40, false, false, radio_ch);
}

static void advance(uint32_t ms) {
  uint32_t end = now_ms + ms;
  int i;
  while ((int32_t)(end - now_ms) > 0) {
    now_ms += STEP_MS;
    for (i = 0; i < MAX_TX; i++) {
      tx_t *t = &tx[i];
      uint16_t flen;
      if (!t->used || t->bps == 0) continue;
      flen = t->bps >= 20000 ? 1200 : (t->bps >= 2000 ? 400 : 100);
      t->credit += (double)t->bps * STEP_MS / 1000.0;
      while (t->credit >= flen) {
        t->credit -= flen;
        send_data(t, flen);
      }
    }
    step_stations();
    if (ap_ch && (int32_t)(now_ms - ap_next_ms) >= 0) {
      ap_next_ms += ap_interval;
      if ((int32_t)(now_ms - ap_next_ms) > 1000) ap_next_ms = now_ms + ap_interval;
      send_beacon();
    }
    jc_on_button_level(&core, btn_level, now_ms);
    jc_tick(&core, now_ms);
  }
}

/* ---------------- 설정과 명령 ---------------- */

static bool parse_mac(const char *s, uint8_t mac[6]) {
  unsigned v[6];
  int i;
  if (sscanf(s, "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6) return false;
  for (i = 0; i < 6; i++) mac[i] = (uint8_t)v[i];
  return true;
}

static void add_dev(const char *name, const char *kind, const char *mac, int relay, uint32_t thr,
                    int sustain, int silent) {
  jc_device_cfg_t *d;
  if (ndev >= JC_MAX_DEVICES) {
    fprintf(stderr, "judge_sim: at most %d devices\n", JC_MAX_DEVICES);
    exit(2);
  }
  d = &devs[ndev];
  snprintf(dev_names[ndev], JC_NAME_MAX, "%s", name);
  snprintf(dev_kinds[ndev], JC_NAME_MAX, "%s", kind);
  d->name = dev_names[ndev];
  d->kind = dev_kinds[ndev];
  if (!parse_mac(mac, d->mac)) {
    fprintf(stderr, "judge_sim: bad MAC format: %s\n", mac);
    exit(2);
  }
  d->relay = (int8_t)relay;
  d->thresh_bps = thr;
  d->sustain_sec = (uint8_t)sustain;
  d->silent_sec = (uint16_t)silent;
  ndev++;
}

/* --dev 이름:종류:MAC(- 로 구분):릴레이:기준:연속초:침묵초 */
static void add_dev_arg(const char *arg) {
  char buf[128], name[32], kind[32], mac[32];
  int relay, sustain, silent;
  unsigned long thr;
  char *p;
  snprintf(buf, sizeof buf, "%s", arg);
  for (p = buf; *p; p++) {
    if (*p == ':') *p = ' ';
  }
  if (sscanf(buf, "%31s %31s %31s %d %lu %d %d", name, kind, mac, &relay, &thr, &sustain, &silent) != 7) {
    fprintf(stderr, "judge_sim: bad --dev format: %s\n", arg);
    exit(2);
  }
  for (p = mac; *p; p++) {
    if (*p == '-') *p = ':';
  }
  add_dev(name, kind, mac, relay, (uint32_t)thr, sustain, silent);
}

static void boot(void) {
  int rc;
#ifdef JC_SIM_OPENSSL
  if (sign_key) {
    /* 진짜 보드처럼 켜질 때 공개키를 알린다: PUBKEY,<X 32바이트><Y 32바이트> */
    unsigned char pub[80];
    size_t publen = 0, k;
    if (EVP_PKEY_get_octet_string_param(sign_key, "pub", pub, sizeof pub, &publen) == 1 &&
        publen == 65 && pub[0] == 0x04) {
      fputs("PUBKEY,", stdout);
      for (k = 1; k < publen; k++) printf("%02x", pub[k]);
      putchar('\n');
    }
  }
#endif
  rc = jc_init(&core, &cfg, devs, ndev, &hal, now_ms);
  if (rc != JC_OK) {
    printf("#INIT_ERROR,%d\n", rc);
    fflush(stdout);
    exit(3);
  }
}

static void handle(char *line) {
  char *tok;
  if (line[0] != '!') {
    jc_on_serial_line(&core, line, now_ms);
    return;
  }
  tok = strtok(line + 1, " \t");
  if (!tok) return;
  if (strcmp(tok, "t") == 0) {
    char *a = strtok(NULL, " \t");
    advance(a ? (uint32_t)strtoul(a, NULL, 10) : 1000u);
    printf("#T,%lu\n", (unsigned long)now_ms);
  } else if (strcmp(tok, "air") == 0) {
    char *d = strtok(NULL, " \t"), *b = strtok(NULL, " \t");
    char *chs = strtok(NULL, " \t"), *bs = strtok(NULL, " \t");
    int i, idx = d ? jc_find_device(&core, d) : -1;
    if (idx < 0 || !b) {
      puts("#ERR,air");
      return;
    }
    for (i = 0; i < MAX_TX; i++) {
      if (tx[i].used && memcmp(tx[i].mac, core.dev[idx].mac, 6) == 0) break;
    }
    if (i == MAX_TX) {
      for (i = 0; i < MAX_TX && tx[i].used; i++) {}
      if (i < MAX_TX) tx[i].credit = 0;
    }
    if (i == MAX_TX) {
      puts("#ERR,air_full");
      return;
    }
    /* 이미 보내고 있던 기기는 쌓인 양(credit)을 그대로 둔다. 속도를 자주 다시 알려 줘도
       초당 수십 바이트짜리 느린 기기의 프레임이 사라지지 않게 하기 위해서다. */
    tx[i].used = true;
    memcpy(tx[i].mac, core.dev[idx].mac, 6);
    tx[i].bps = (uint32_t)strtoul(b, NULL, 10);
    tx[i].ch = chs ? (uint8_t)atoi(chs) : 0;
    tx[i].custom_bssid = bs != NULL && parse_mac(bs, tx[i].bssid);
    if (tx[i].bps == 0) tx[i].credit = 0;
  } else if (strcmp(tok, "ap") == 0) {
    char *a = strtok(NULL, " \t"), *iv = strtok(NULL, " \t"), *csa = strtok(NULL, " \t");
    ap_ch = (a && strcmp(a, "off") != 0) ? (uint8_t)atoi(a) : 0;
    ap_interval = iv ? (uint32_t)strtoul(iv, NULL, 10) : 102u;
    if (ap_interval == 0) ap_interval = 102;
    ap_csa = csa ? (uint8_t)atoi(csa) : 0;
    ap_next_ms = now_ms + ap_interval;
  } else if (strcmp(tok, "leak") == 0) {
    char *a = strtok(NULL, " \t");
    leak = a && atoi(a) != 0;
  } else if (strcmp(tok, "stuck") == 0) {
    char *a = strtok(NULL, " \t");
    relay_stuck = a && atoi(a) != 0;
  } else if (strcmp(tok, "btn") == 0) {
    char *a = strtok(NULL, " \t");
    core.now_ms = now_ms;
    if (a && strcmp(a, "long") == 0) jc_button_long(&core);
    else jc_button_short(&core);
    jc_tick(&core, now_ms);
  } else if (strcmp(tok, "hold") == 0) {
    char *a = strtok(NULL, " \t");
    btn_level = true;
    advance(a ? (uint32_t)strtoul(a, NULL, 10) : 5000u);
    btn_level = false;
    advance(100);
  } else if (strcmp(tok, "sta") == 0) {
    char *m = strtok(NULL, " \t"), *b = strtok(NULL, " \t");
    char *r = strtok(NULL, " \t"), *bt = strtok(NULL, " \t");
    uint8_t mac[6];
    int k, free_k = -1;
    if (!m || !b || !parse_mac(m, mac)) {
      puts("#ERR,sta");
      return;
    }
    for (k = 0; k < MAX_STA; k++) {
      if (sta[k].used && memcmp(sta[k].mac, mac, 6) == 0) break;
      if (!sta[k].used && free_k < 0) free_k = k;
    }
    if (strcmp(b, "off") == 0 || strcmp(b, "on") == 0) {
      if (k < MAX_STA) sta[k].plugged = strcmp(b, "on") == 0;
      else puts("#ERR,sta_unknown");
      return;
    }
    if (k == MAX_STA) {
      if (free_k < 0) {
        puts("#ERR,sta_full");
        return;
      }
      k = free_k;
      memset(&sta[k], 0, sizeof sta[k]);
      sta[k].used = true;
      memcpy(sta[k].mac, mac, 6);
      sta[k].plugged = true;
      sta[k].relay = r ? atoi(r) : -1;
      if (sta[k].relay < -1 || sta[k].relay > 7) sta[k].relay = -1;
      sta[k].boot_ms = bt ? (uint32_t)strtoul(bt, NULL, 10) : 3000u;
      if (sta[k].relay < 0) {
        /* 따로 전원을 받는 기기는 이미 켜져서 접속해 있다고 본다 */
        sta[k].on = true;
        sta[k].joined = true;
      }
    }
    sta[k].bps = (uint32_t)strtoul(b, NULL, 10);
  } else if (strcmp(tok, "level") == 0) {
    char *a = strtok(NULL, " \t");
    btn_level = a && atoi(a) != 0;
  } else if (strcmp(tok, "raw") == 0) {
    char *a = strtok(NULL, " \t");
    uint8_t f[256];
    size_t n = 0;
    while (a && a[0] && a[1] && n < sizeof f) {
      unsigned v;
      if (sscanf(a, "%2x", &v) != 1) break;
      f[n++] = (uint8_t)v;
      a += 2;
    }
    jc_on_raw_frame(&core, f, (uint16_t)n, (uint16_t)n, -50, false, false, radio_ch);
  } else if (strcmp(tok, "wipe") == 0) {
    have_stored = false;
    memset(&stored, 0, sizeof stored);
    if (state_file) remove(state_file);
    have_table = false;
    memset(&table_mem, 0, sizeof table_mem);
    if (table_file) remove(table_file);
  } else if (strcmp(tok, "reboot") == 0) {
    int k;
    memset(tx, 0, sizeof tx); /* 전원이 다시 들어온 기기들은 처음부터 다시 붙는다고 본다 */
    /* 진짜 보드는 켜질 때 릴레이를 모두 끈 뒤(pins_init) 목록 기기만 다시 켠다 */
    memset(relay_state, 0, sizeof relay_state);
    for (k = 0; k < MAX_STA; k++) {
      if (sta[k].used && sta[k].relay >= 0) {
        sta[k].on = false;
        sta[k].joined = false;
      }
    }
    boot();
  } else if (strcmp(tok, "quit") == 0) {
    puts("#OK");
    fflush(stdout);
    exit(0);
  } else {
    puts("#ERR,unknown");
  }
}

static const char *next_arg(int argc, char **argv, int *i) {
  if (*i + 1 >= argc) {
    fprintf(stderr, "judge_sim: %s needs a value after it\n", argv[*i]);
    exit(2);
  }
  return argv[++*i];
}

int main(int argc, char **argv) {
  char line[512];
  bool default_devs = true;
  int i;

  jc_config_defaults(&cfg);
  cfg.guard_enabled = true;
  cfg.ap_watch = true;
  parse_mac("02:00:00:00:00:aa", cfg.ap_bssid);

  for (i = 1; i < argc; i++) {
    const char *a = argv[i];
    if (strcmp(a, "--guard") == 0) cfg.guard_enabled = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--channel") == 0) cfg.home_channel = (uint8_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--scope") == 0) cfg.approve_scope = strcmp(next_arg(argc, argv, &i), "all") == 0 ? JC_SCOPE_ALL : JC_SCOPE_SCOPED;
    else if (strcmp(a, "--ap-watch") == 0) cfg.ap_watch = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--bssid") == 0) parse_mac(next_arg(argc, argv, &i), cfg.ap_bssid);
    else if (strcmp(a, "--silence") == 0) {
      const char *v = next_arg(argc, argv, &i);
      cfg.silence_policy = strcmp(v, "cut") == 0 ? JC_SILENCE_CUT : (strcmp(v, "off") == 0 ? JC_SILENCE_OFF : JC_SILENCE_ALERT);
    } else if (strcmp(a, "--move") == 0) cfg.move_policy = strcmp(next_arg(argc, argv, &i), "cut") == 0 ? JC_MOVE_CUT : JC_MOVE_FOLLOW;
    else if (strcmp(a, "--hunt") == 0) cfg.hunt_enabled = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--approve-sec") == 0) cfg.approve_sec = (uint16_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--request-timeout") == 0) cfg.request_timeout_sec = (uint16_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--req-limit") == 0) cfg.req_limit = (uint8_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--grace") == 0) cfg.boot_grace_sec = (uint16_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--max-moves") == 0) cfg.max_moves = (uint8_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--latch") == 0) cfg.latch_cut = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--fail-closed") == 0) cfg.fail_closed_on_blank = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--state-file") == 0) state_file = next_arg(argc, argv, &i);
    else if (strcmp(a, "--table-file") == 0) table_file = next_arg(argc, argv, &i);
    else if (strcmp(a, "--no-table") == 0) no_table = true;
    else if (strcmp(a, "--enroll") == 0) cfg.enroll_enabled = atoi(next_arg(argc, argv, &i)) != 0;
    else if (strcmp(a, "--relays") == 0) cfg.relay_mask = (uint8_t)strtoul(next_arg(argc, argv, &i), NULL, 0);
    else if (strcmp(a, "--learn-sec") == 0) cfg.enroll_learn_sec = (uint32_t)strtoul(next_arg(argc, argv, &i), NULL, 10);
    else if (strcmp(a, "--scan-sec") == 0) cfg.enroll_scan_sec = (uint16_t)atoi(next_arg(argc, argv, &i));
    else if (strcmp(a, "--enroll-bps") == 0) cfg.enroll_thresh_bps = (uint32_t)strtoul(next_arg(argc, argv, &i), NULL, 10);
    else if (strcmp(a, "--sign-key") == 0) { key_file = next_arg(argc, argv, &i); cfg.sign_events = true; }
    else if (strcmp(a, "--start-ms") == 0) now_ms = (uint32_t)strtoul(next_arg(argc, argv, &i), NULL, 10);
    else if (strcmp(a, "--dev") == 0) { if (default_devs) { default_devs = false; ndev = 0; } add_dev_arg(next_arg(argc, argv, &i)); }
    else {
      fprintf(stderr, "judge_sim: unknown option %s\n", a);
      return 2;
    }
  }
  if (default_devs) {
    /* config.example.yaml 과 같은 예시 기기들 (MAC 은 가짜) */
    add_dev("living", "camera", "02:00:00:00:00:01", 0, 50000, 3, 20);
    add_dev("fakeplug", "fake_plug", "02:00:00:00:00:02", 1, 5000, 3, 20);
    add_dev("door", "camera", "02:00:00:00:00:03", 2, 50000, 3, 20);
    add_dev("desk_plug", "plug", "02:00:00:00:00:04", -1, 20000, 3, 0);
  }

  hal.ctx = NULL;
  hal.relay_set = h_relay;
  hal.led_mode = h_led;
  hal.write_line = h_line;
  hal.set_channel = h_channel;
  hal.persist_load = h_load;
  hal.persist_save = h_save;
  if (!no_table) {
    hal.table_load = h_table_load;
    hal.table_save = h_table_save;
  }
#ifdef JC_SIM_OPENSSL
  load_key();
  hal.sign = key_file ? h_sign : NULL;
#else
  if (key_file) {
    fprintf(stderr, "judge_sim: built without signing support (OpenSSL is needed)\n");
    return 2;
  }
#endif

  setvbuf(stdout, NULL, _IOLBF, 0);
  ap_ch = cfg.home_channel;
  ap_next_ms = now_ms + ap_interval;
  boot();
  puts("#OK");
  fflush(stdout);

  while (fgets(line, sizeof line, stdin)) {
    size_t n = strlen(line);
    while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = '\0';
    handle(line);
    puts("#OK");
    fflush(stdout);
  }
  return 0;
}
