idf_component_register(SRCS "src/otbr_ota.c"
                       INCLUDE_DIRS "include"
                       PRIV_REQUIRES app_update esp_app_format esp_http_client esp_http_server esp-tls esp_timer
                                     mbedtls spiffs esp_br_http_ota esp_ot_br_server esp_rcp_update)

if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    # Only the SHA-256 of the token is compiled in, so the published firmware image does not leak it.
    set(token_file "${COMPONENT_DIR}/../../secrets/ota_token")
    if(NOT EXISTS "${token_file}")
        message(FATAL_ERROR "OTA token not found at ${token_file}. otbr_builder/firmware.py provides it per build.")
    endif()
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${token_file}")
    file(READ "${token_file}" token)
    string(STRIP "${token}" token)
    string(LENGTH "${token}" token_len)
    if(token_len LESS 32)
        message(FATAL_ERROR "OTA token in ${token_file} must be at least 32 characters")
    endif()
    string(SHA256 token_sha256 "${token}")
    target_compile_definitions(${COMPONENT_LIB} PRIVATE OTBR_OTA_TOKEN_SHA256="${token_sha256}")
endif()
