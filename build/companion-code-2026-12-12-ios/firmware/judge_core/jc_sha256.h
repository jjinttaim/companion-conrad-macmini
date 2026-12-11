/* 작은 SHA-256 구현 (FIPS 180-4). 사건 기록 서명 사슬에 쓴다. */
#ifndef JC_SHA256_H
#define JC_SHA256_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  uint32_t state[8];
  uint64_t bitlen;
  uint8_t buf[64];
  uint8_t buflen;
} jc_sha256_t;

void jc_sha256_init(jc_sha256_t *s);
void jc_sha256_update(jc_sha256_t *s, const void *data, size_t len);
void jc_sha256_final(jc_sha256_t *s, uint8_t out[32]);

#ifdef __cplusplus
}
#endif
#endif
