# 판사의 규칙(judge_core)과 팀 설정(judge_config)은 Arduino 스케치와 같은 파일을 그대로 씁니다.
set(CORE_DIR "${CMAKE_CURRENT_LIST_DIR}/../../judge_core")
set(CONFIG_DIR "${CMAKE_CURRENT_LIST_DIR}/../../judge_config")

idf_component_register(
    SRCS "judge_main.c" "sign_soft.c" "${CORE_DIR}/judge_core.c" "${CORE_DIR}/jc_sha256.c"
    INCLUDE_DIRS "." "${CORE_DIR}" "${CONFIG_DIR}"
    PRIV_REQUIRES esp_wifi nvs_flash esp_driver_gpio esp_driver_uart esp_driver_usb_serial_jtag
                  esp_timer esp_event mbedtls
)
