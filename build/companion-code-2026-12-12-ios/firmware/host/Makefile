# 판사 칩 핵심 로직을 PC 에서 빌드합니다 (보드 필요 없음).
#   make            시뮬레이터(judge_sim)와 단위 테스트(test_core, test_fake) 빌드
#   make test       단위 테스트 실행 (메모리 오류 검사 포함)
#   make clean
CC ?= gcc
CORE = ../judge_core
CFLAGS ?= -std=c99 -O1 -g -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wformat=2 -I$(CORE)
SAN = -fsanitize=address,undefined -fno-omit-frame-pointer
CORE_SRC = $(CORE)/judge_core.c $(CORE)/jc_sha256.c
FAKE = ../fake_iot_device_v2

# OpenSSL 이 있으면 시뮬레이터에 서명 기능을 넣는다 (없어도 나머지는 다 된다)
HAVE_SSL := $(shell echo '\#include <openssl/evp.h>' | $(CC) -E - >/dev/null 2>&1 && echo yes)
ifeq ($(HAVE_SSL),yes)
SIM_SSL = -DJC_SIM_OPENSSL
SIM_LIBS = -lcrypto
endif

all: judge_sim test_core test_fake

judge_sim: judge_sim.c $(CORE_SRC) $(CORE)/judge_core.h
	$(CC) $(CFLAGS) -D_POSIX_C_SOURCE=200809L -DJC_FW_SUFFIX='"-sim"' $(SIM_SSL) -Wno-deprecated-declarations -o $@ judge_sim.c $(CORE_SRC) $(SIM_LIBS)

test_core: test_core.c $(CORE_SRC) $(CORE)/judge_core.h
	$(CC) $(CFLAGS) $(SAN) -o $@ test_core.c $(CORE_SRC)

# 가짜 감염 IoT 기기의 계산 부분 (명령 읽기, 속도 계산)
test_fake: test_fake.c $(FAKE)/fake_core.h
	$(CC) $(CFLAGS) $(SAN) -I$(FAKE) -o $@ test_fake.c

test: test_core test_fake
	./test_core
	./test_fake

clean:
	rm -f judge_sim test_core test_fake

.PHONY: all test clean
