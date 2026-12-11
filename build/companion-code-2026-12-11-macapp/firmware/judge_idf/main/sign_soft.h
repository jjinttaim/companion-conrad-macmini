/* 사건 기록 서명 (소프트웨어 키 방식). 설명은 sign_soft.c 에 있습니다. */
#ifndef SIGN_SOFT_H
#define SIGN_SOFT_H

#include <stdbool.h>
#include <stdint.h>

/* 키를 준비하고 공개키를 "PUBKEY,<hex>" 한 줄로 알린다. 실패하면 false */
bool sign_soft_init(void (*write_line)(void *ctx, const char *line));

/* jc_hal_t.sign 에 넣는 함수. digest(32바이트)에 서명해 r||s(64바이트)를 돌려준다 */
bool sign_soft_sign(void *ctx, const uint8_t digest[32], uint8_t sig[64]);

#endif
