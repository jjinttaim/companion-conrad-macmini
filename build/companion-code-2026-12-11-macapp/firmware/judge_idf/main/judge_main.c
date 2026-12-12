/*
  CompAnIon 판사 칩 v0.4, ESP-IDF 빌드 (ESP32-S3).

  이 파일은 "보드 역할"만 합니다: 와이파이 엿듣기, 릴레이와 LED 핀, 버튼, 시리얼, 저장소.
  판사의 규칙은 전부 ../../judge_core/judge_core.c 에 있고, Arduino 스케치와 같은 파일입니다.
  팀이 바꾸는 설정은 ../../judge_config/judge_config.h 에 있습니다.

  시리얼은 보드의 두 USB 포트(UART0, USB-Serial-JTAG) 어느 쪽에 Pi 를 꽂아도 되게
  양쪽으로 똑같이 내보내고 양쪽에서 받습니다. 115200bps, 한 줄씩.
*/
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"
#include "soc/soc_caps.h"

#if SOC_USB_SERIAL_JTAG_SUPPORTED
#include "driver/usb_serial_jtag.h"
#endif

#include "judge_config.h"
#include "judge_core.h"
#include "sign_soft.h"

static jc_core_t core;
static portMUX_TYPE core_mux = portMUX_INITIALIZER_UNLOCKED;

static const int RELAY_PINS[] = JUDGE_RELAY_PINS;
static const int DEVICE_LED_PINS[] = JUDGE_DEVICE_LED_PINS;
#define NUM_RELAYS ((int)(sizeof(RELAY_PINS) / sizeof(RELAY_PINS[0])))
#define NUM_DEVICE_LEDS ((int)(sizeof(DEVICE_LED_PINS) / sizeof(DEVICE_LED_PINS[0])))

static jc_led_mode_t led_modes[JC_LED_COUNT];

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

/* ------------------------------------------------------------------ */
/* 시리얼                                                              */
/* ------------------------------------------------------------------ */

typedef struct {
  char buf[JC_CMD_MAX + 8];
  size_t len;
  bool overflow;
} line_reader_t;

static line_reader_t rd_uart, rd_usb;

static void io_init(void) {
  const uart_config_t uc = {
      .baud_rate = 115200,
      .data_bits = UART_DATA_8_BITS,
      .parity = UART_PARITY_DISABLE,
      .stop_bits = UART_STOP_BITS_1,
      .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
      .source_clk = UART_SCLK_DEFAULT,
  };
  uart_driver_install(UART_NUM_0, 1024, 4096, 0, NULL, 0);
  uart_param_config(UART_NUM_0, &uc);
#if SOC_USB_SERIAL_JTAG_SUPPORTED
  {
    usb_serial_jtag_driver_config_t jc = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    jc.tx_buffer_size = 4096;
    jc.rx_buffer_size = 1024;
    usb_serial_jtag_driver_install(&jc);
  }
#endif
}

static void io_write_line(void *ctx, const char *line) {
  const size_t n = strlen(line);
  (void)ctx;
  uart_write_bytes(UART_NUM_0, line, n);
  uart_write_bytes(UART_NUM_0, "\n", 1);
#if SOC_USB_SERIAL_JTAG_SUPPORTED
  if (usb_serial_jtag_is_connected()) {
    /* 받는 쪽이 없으면 기다리지 않고 버린다. 시리얼 때문에 판정이 멈추면 안 된다 */
    usb_serial_jtag_write_bytes(line, n, pdMS_TO_TICKS(5));
    usb_serial_jtag_write_bytes("\n", 1, pdMS_TO_TICKS(5));
  }
#endif
}

static void feed_bytes(line_reader_t *r, const uint8_t *data, int n) {
  int i;
  for (i = 0; i < n; i++) {
    const char ch = (char)data[i];
    if (ch == '\n' || ch == '\r') {
      if (r->overflow) {
        jc_on_serial_line(&core, "?too_long", now_ms()); /* ignored_command 로 기록된다 */
      } else if (r->len > 0) {
        r->buf[r->len] = '\0';
        jc_on_serial_line(&core, r->buf, now_ms());
      }
      r->len = 0;
      r->overflow = false;
    } else if (r->len + 1 < sizeof r->buf) {
      r->buf[r->len++] = ch;
    } else {
      r->overflow = true;
    }
  }
}

static void io_poll(void) {
  uint8_t tmp[64];
  int n = uart_read_bytes(UART_NUM_0, tmp, sizeof tmp, 0);
  if (n > 0) feed_bytes(&rd_uart, tmp, n);
#if SOC_USB_SERIAL_JTAG_SUPPORTED
  n = usb_serial_jtag_read_bytes(tmp, sizeof tmp, 0);
  if (n > 0) feed_bytes(&rd_usb, tmp, n);
#endif
}

/* ------------------------------------------------------------------ */
/* 핀: 릴레이, LED, 버튼                                               */
/* ------------------------------------------------------------------ */

static void relay_write(int relay, bool power_on) {
  int level;
  if (relay < 0 || relay >= NUM_RELAYS || RELAY_PINS[relay] < 0) return;
  level = JUDGE_RELAY_ACTIVE_LOW ? !power_on : power_on;
  gpio_set_level((gpio_num_t)RELAY_PINS[relay], level);
}

static void hal_relay(void *ctx, int relay, bool power_on) {
  (void)ctx;
  relay_write(relay, power_on);
}

static void hal_led(void *ctx, int led, jc_led_mode_t mode) {
  (void)ctx;
  if (led >= 0 && led < JC_LED_COUNT) led_modes[led] = mode;
}

static int led_pin(int led) {
  if (led == JC_LED_BUTTON) return JUDGE_BUTTON_LED_PIN;
  if (led == JC_LED_ALERT) return JUDGE_ALERT_LED_PIN;
  if (led - 2 < NUM_DEVICE_LEDS) return DEVICE_LED_PINS[led - 2];
  return -1;
}

static void pins_init(void) {
  int i;
  /* 릴레이는 먼저 "꺼짐(전원 차단)" 값을 써 두고 출력으로 바꾼다.
     부팅 순간에 기기 전원이 잠깐 들어오는 일을 막는다. 켜는 것은 jc_init 이 한다. */
  for (i = 0; i < NUM_RELAYS; i++) {
    if (RELAY_PINS[i] < 0) continue;
    gpio_reset_pin((gpio_num_t)RELAY_PINS[i]);
    relay_write(i, false);
    gpio_set_direction((gpio_num_t)RELAY_PINS[i], GPIO_MODE_OUTPUT);
    relay_write(i, false);
  }
  for (i = 0; i < JC_LED_COUNT; i++) {
    const int pin = led_pin(i);
    if (pin < 0) continue;
    gpio_reset_pin((gpio_num_t)pin);
    gpio_set_direction((gpio_num_t)pin, GPIO_MODE_OUTPUT);
    gpio_set_level((gpio_num_t)pin, 0);
  }
  gpio_reset_pin((gpio_num_t)JUDGE_BUTTON_PIN);
  gpio_set_direction((gpio_num_t)JUDGE_BUTTON_PIN, GPIO_MODE_INPUT);
  gpio_set_pull_mode((gpio_num_t)JUDGE_BUTTON_PIN, GPIO_PULLUP_ONLY);
}

static void leds_refresh(uint32_t t) {
  int i;
  for (i = 0; i < JC_LED_COUNT; i++) {
    const int pin = led_pin(i);
    bool on = false;
    if (pin < 0) continue;
    switch (led_modes[i]) {
      case JC_LED_ON: on = true; break;
      case JC_LED_SLOW: on = (t / 500u) % 2u; break;   /* 느리게: 승인 대기 */
      case JC_LED_FAST: on = (t / 150u) % 2u; break;   /* 빠르게: 차단됨 */
      default: on = false; break;
    }
    gpio_set_level((gpio_num_t)pin, on ? 1 : 0);
  }
}

/* ------------------------------------------------------------------ */
/* 저장소 (재부팅해도 남는 값)                                         */
/* ------------------------------------------------------------------ */

static bool hal_persist_load(void *ctx, jc_persist_t *out) {
  nvs_handle_t h;
  size_t len = sizeof *out;
  bool ok;
  (void)ctx;
  if (nvs_open("judge", NVS_READONLY, &h) != ESP_OK) return false;
  ok = nvs_get_blob(h, "state", out, &len) == ESP_OK && len == sizeof *out;
  nvs_close(h);
  return ok;
}

static void hal_persist_save(void *ctx, const jc_persist_t *in) {
  nvs_handle_t h;
  (void)ctx;
  if (nvs_open("judge", NVS_READWRITE, &h) != ESP_OK) return;
  if (nvs_set_blob(h, "state", in, sizeof *in) == ESP_OK) nvs_commit(h);
  nvs_close(h);
}

/* 버튼으로 등록한 기기 목록 (v0.4). NVS 암호화를 켠 보드에서는 이것도 암호화되어 저장된다 */
static bool hal_table_load(void *ctx, jc_table_t *out) {
  nvs_handle_t h;
  size_t len = sizeof *out;
  bool ok;
  (void)ctx;
  if (nvs_open("judge", NVS_READONLY, &h) != ESP_OK) return false;
  ok = nvs_get_blob(h, "table", out, &len) == ESP_OK && len == sizeof *out;
  nvs_close(h);
  return ok;
}

static bool hal_table_save(void *ctx, const jc_table_t *in) {
  nvs_handle_t h;
  bool ok;
  (void)ctx;
  if (nvs_open("judge", NVS_READWRITE, &h) != ESP_OK) return false;
  ok = nvs_set_blob(h, "table", in, sizeof *in) == ESP_OK && nvs_commit(h) == ESP_OK;
  nvs_close(h);
  return ok;
}

/* ------------------------------------------------------------------ */
/* 와이파이 엿듣기                                                     */
/* ------------------------------------------------------------------ */

static void hal_lock(void *ctx) {
  (void)ctx;
  portENTER_CRITICAL(&core_mux);
}
static void hal_unlock(void *ctx) {
  (void)ctx;
  portEXIT_CRITICAL(&core_mux);
}

static void hal_set_channel(void *ctx, uint8_t ch) {
  (void)ctx;
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE); /* 20MHz 폭으로 고정 */
}

/* 와이파이 작업 안에서 불리므로 짧게 끝낸다 */
static void sniffer_cb(void *buf, wifi_promiscuous_pkt_type_t type) {
  const wifi_promiscuous_pkt_t *pkt = (const wifi_promiscuous_pkt_t *)buf;
  uint16_t sig_len, cap;
  if (type != WIFI_PKT_DATA && type != WIFI_PKT_MGMT) return;
  if (pkt->rx_ctrl.rx_state != 0) return; /* 수신 오류가 난 프레임 */
  sig_len = (uint16_t)pkt->rx_ctrl.sig_len; /* FCS 4바이트 포함 */
  cap = (uint16_t)(sig_len >= 4 ? sig_len - 4 : 0);
  /* 데이터 프레임은 헤더만, 비컨은 채널 정보가 든 앞부분만 읽는다 */
  if (type == WIFI_PKT_DATA) {
    if (cap > 32) cap = 32;
  } else if (cap > 512) {
    cap = 512;
  }
  jc_on_raw_frame(&core, pkt->payload, cap, sig_len, (int8_t)pkt->rx_ctrl.rssi,
                  pkt->rx_ctrl.aggregation != 0, pkt->rx_ctrl.cwb != 0,
                  (uint8_t)pkt->rx_ctrl.channel);
}

static void wifi_sniffer_start(void) {
  wifi_init_config_t wcfg = WIFI_INIT_CONFIG_DEFAULT();
  /* 한국에서 쓰는 2.4GHz 채널 1~13 을 모두 들을 수 있게 한다 */
  wifi_country_t country = {.cc = "KR", .schan = 1, .nchan = 13, .policy = WIFI_COUNTRY_POLICY_MANUAL};
  const wifi_promiscuous_filter_t filter = {
      .filter_mask = WIFI_PROMIS_FILTER_MASK_DATA | WIFI_PROMIS_FILTER_MASK_DATA_MPDU |
                     WIFI_PROMIS_FILTER_MASK_DATA_AMPDU | WIFI_PROMIS_FILTER_MASK_MGMT,
  };
  ESP_ERROR_CHECK(esp_event_loop_create_default());
  ESP_ERROR_CHECK(esp_wifi_init(&wcfg));
  ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
  /* 판사 칩은 어떤 와이파이에도 접속하지 않는다. 듣기만 한다. */
  ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_NULL));
  ESP_ERROR_CHECK(esp_wifi_start());
  esp_wifi_set_country(&country);
  ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));
  ESP_ERROR_CHECK(esp_wifi_set_promiscuous_rx_cb(&sniffer_cb));
  ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
}

/* ------------------------------------------------------------------ */
/* 시작과 주 루프                                                      */
/* ------------------------------------------------------------------ */

void app_main(void) {
  jc_config_t cfg;
  jc_hal_t hal = {0};
  esp_err_t err;
  int rc;

  pins_init(); /* 가장 먼저: 릴레이를 꺼진 상태로 붙잡는다 */
  io_init();

  err = nvs_flash_init();
  if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    /* 저장소를 읽을 수 없다. 지우고 다시 만든다. 끊긴 기록도 사라지므로,
       JUDGE_FAIL_CLOSED_ON_BLANK 를 켠 보드는 모두 끊은 채로 시작한다. */
    nvs_flash_erase();
    err = nvs_flash_init();
  }

  wifi_sniffer_start();

  judge_fill_config(&cfg);
  hal.relay_set = hal_relay;
  hal.led_mode = hal_led;
  hal.write_line = io_write_line;
  hal.set_channel = hal_set_channel;
  hal.persist_load = err == ESP_OK ? hal_persist_load : NULL;
  hal.persist_save = err == ESP_OK ? hal_persist_save : NULL;
  hal.table_load = err == ESP_OK ? hal_table_load : NULL;
  hal.table_save = err == ESP_OK ? hal_table_save : NULL; /* 저장소가 없으면 버튼 등록을 받지 않는다 */
  hal.lock = hal_lock;
  hal.unlock = hal_unlock;
#if CONFIG_JUDGE_SIGN_SOFTKEY
  if (sign_soft_init(io_write_line)) {
    hal.sign = sign_soft_sign;
    cfg.sign_events = true;
  }
#endif

  rc = jc_init(&core, &cfg, JUDGE_DEVICES, (uint8_t)JUDGE_NUM_DEVICES, &hal, now_ms());
  if (rc != JC_OK) {
    /* 설정이 잘못됐다. 릴레이는 모두 꺼 둔 채로 멈추고 이유를 계속 알린다. */
    char line[64];
    for (;;) {
      snprintf(line, sizeof line, "EVENT,%lu,-,config_error_%d", (unsigned long)now_ms(), rc);
      io_write_line(NULL, line);
      if (JUDGE_BUTTON_LED_PIN >= 0) gpio_set_level((gpio_num_t)JUDGE_BUTTON_LED_PIN, (now_ms() / 100u) % 2u);
      vTaskDelay(pdMS_TO_TICKS(2000));
    }
  }

  for (;;) {
    const uint32_t t = now_ms();
    io_poll();
    jc_on_button_level(&core, gpio_get_level((gpio_num_t)JUDGE_BUTTON_PIN) == 0, t);
    jc_tick(&core, t);
    leds_refresh(t);
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}
