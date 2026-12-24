idf_component_register(SRCS "src/otbr_ota.c"
                       INCLUDE_DIRS "include"
                       PRIV_REQUIRES app_update esp_app_format esp_http_client esp_http_server esp-tls esp_timer
                                     mbedtls nvs_flash spiffs esp_br_http_ota esp_ot_br_server esp_rcp_update)

if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    # Only the SHA-256 of the token is compiled in, so the published firmware image does not leak it.
    # An empty or missing token builds an open image: OTA works without a key until one is stored in NVS.
    set(token_file "${COMPONENT_DIR}/../../secrets/ota_token")
    set(token "")
    if(EXISTS "${token_file}")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${token_file}")
        file(READ "${token_file}" token)
        string(STRIP "${token}" token)
    endif()
    string(LENGTH "${token}" token_len)
    if(token_len EQUAL 0)
        set(token_sha256 "")
    elseif(token_len LESS 32)
        message(FATAL_ERROR "OTA token in ${token_file} must be at least 32 characters")
    else()
        string(SHA256 token_sha256 "${token}")
    endif()
    target_compile_definitions(${COMPONENT_LIB} PRIVATE OTBR_OTA_TOKEN_SHA256="${token_sha256}")
endif()
