# CompAnIon 판사 칩 (ESP-IDF 빌드). Secure Boot 와 Flash Encryption 을 켤 수 있는 빌드입니다.
# 사용법은 firmware/README.md 와 docs/LOCKING.md 를 보세요.
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(companion_judge)
