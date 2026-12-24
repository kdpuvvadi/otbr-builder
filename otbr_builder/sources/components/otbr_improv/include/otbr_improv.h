#pragma once

#include <stdbool.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Decide whether Improv serial runs on this boot: only while no Wi-Fi credentials are stored.
 *
 * Call after nvs_flash_init() and before launch_openthread_border_router().
 */
esp_err_t otbr_improv_init(void);

/**
 * @brief Called by the border router in place of starting the serial console.
 *
 * Returns true when Improv owns the console port; it calls start_console() once Wi-Fi is set up.
 */
bool esp_br_console_takeover(void (*start_console)(void));

#ifdef __cplusplus
}
#endif
