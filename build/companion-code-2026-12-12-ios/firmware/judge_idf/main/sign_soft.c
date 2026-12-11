/*
  사건 기록 서명, 소프트웨어 키 방식 (menuconfig 에서 JUDGE_SIGN_SOFTKEY 를 켰을 때만 동작).

  처음 켤 때 칩 안의 난수 발생기로 ECDSA P-256 키를 만들어 NVS 에 보관하고,
  EVENT 줄마다 서명해 SIG 줄을 붙입니다. Pi 나 앱은 공개키로 "이 기록은 판사 칩이 썼다"를
  확인할 수 있습니다 (pi/companion/judiciary/verify.py).

  ATECC608 과의 차이: ATECC608 은 키를 칩 밖으로 절대 내보내지 않습니다. 이 방식의 키는
  플래시에 있으므로, Flash Encryption 과 NVS 암호화를 켠 보드에서만 보호됩니다.
*/
#include "sign_soft.h"

#include <stdio.h>
#include <string.h>

#include "sdkconfig.h"

#if CONFIG_JUDGE_SIGN_SOFTKEY

#include "nvs.h"
#include "psa/crypto.h"

static psa_key_id_t key_id;

static bool import_key(const uint8_t *priv, size_t len) {
  psa_key_attributes_t attr = PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_usage_flags(&attr, PSA_KEY_USAGE_SIGN_HASH);
  psa_set_key_algorithm(&attr, PSA_ALG_ECDSA(PSA_ALG_SHA_256));
  psa_set_key_type(&attr, PSA_KEY_TYPE_ECC_KEY_PAIR(PSA_ECC_FAMILY_SECP_R1));
  psa_set_key_bits(&attr, 256);
  return psa_import_key(&attr, priv, len, &key_id) == PSA_SUCCESS;
}

bool sign_soft_init(void (*write_line)(void *ctx, const char *line)) {
  static const char HEX[] = "0123456789abcdef";
  uint8_t priv[32], pub[65];
  size_t len = sizeof priv, publen = 0, i;
  char line[8 + 130];
  nvs_handle_t h;
  bool have = false;

  if (psa_crypto_init() != PSA_SUCCESS) return false;
  if (nvs_open("judge_key", NVS_READWRITE, &h) != ESP_OK) return false;
  have = nvs_get_blob(h, "p256", priv, &len) == ESP_OK && len == sizeof priv;

  if (have) {
    if (!import_key(priv, sizeof priv)) have = false;
  }
  if (!have) {
    /* 새 키를 만든다. 내보내서 NVS 에 저장한 뒤, 서명 전용으로 다시 들여온다 */
    psa_key_attributes_t attr = PSA_KEY_ATTRIBUTES_INIT;
    psa_key_id_t tmp;
    psa_set_key_usage_flags(&attr, PSA_KEY_USAGE_EXPORT);
    psa_set_key_type(&attr, PSA_KEY_TYPE_ECC_KEY_PAIR(PSA_ECC_FAMILY_SECP_R1));
    psa_set_key_bits(&attr, 256);
    if (psa_generate_key(&attr, &tmp) != PSA_SUCCESS ||
        psa_export_key(tmp, priv, sizeof priv, &len) != PSA_SUCCESS || len != sizeof priv) {
      nvs_close(h);
      return false;
    }
    psa_destroy_key(tmp);
    if (nvs_set_blob(h, "p256", priv, sizeof priv) != ESP_OK || nvs_commit(h) != ESP_OK ||
        !import_key(priv, sizeof priv)) {
      nvs_close(h);
      return false;
    }
  }
  nvs_close(h);
  memset(priv, 0, sizeof priv);

  /* 공개키: 0x04 뒤에 X(32), Y(32). 앞의 0x04 를 뺀 64바이트를 알린다 */
  if (psa_export_public_key(key_id, pub, sizeof pub, &publen) != PSA_SUCCESS || publen != 65) return false;
  memcpy(line, "PUBKEY,", 7);
  for (i = 0; i < 64; i++) {
    line[7 + 2 * i] = HEX[pub[1 + i] >> 4];
    line[8 + 2 * i] = HEX[pub[1 + i] & 0x0F];
  }
  line[7 + 128] = '\0';
  write_line(NULL, line);
  return true;
}

bool sign_soft_sign(void *ctx, const uint8_t digest[32], uint8_t sig[64]) {
  size_t siglen = 0;
  (void)ctx;
  return psa_sign_hash(key_id, PSA_ALG_ECDSA(PSA_ALG_SHA_256), digest, 32, sig, 64, &siglen) ==
             PSA_SUCCESS && siglen == 64;
}

#else /* 서명 기능을 끈 빌드 */

bool sign_soft_init(void (*write_line)(void *ctx, const char *line)) {
  (void)write_line;
  return false;
}

bool sign_soft_sign(void *ctx, const uint8_t digest[32], uint8_t sig[64]) {
  (void)ctx; (void)digest; (void)sig;
  return false;
}

#endif
