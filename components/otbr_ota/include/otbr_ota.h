#pragma once

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Start the OTA HTTP endpoint and, for a freshly updated image, the rollback health check.
 *
 * Endpoints (port CONFIG_OTBR_OTA_PORT):
 *  - GET  /ota/status  JSON with running version, partition and update state
 *  - POST /ota/update  body: image URL (http:// or https://), header "Authorization: Bearer <token>"
 *
 * Call after the default event loop exists and after esp_br_web_start().
 */
esp_err_t otbr_ota_init(void);

#ifdef __cplusplus
}
#endif
