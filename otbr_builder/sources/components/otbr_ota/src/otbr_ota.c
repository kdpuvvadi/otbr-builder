#include "otbr_ota.h"

#include <ctype.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/param.h>

#include "esp_app_desc.h"
#include "esp_br_http_ota.h"
#include "esp_br_web.h"
#include "esp_check.h"
#include "esp_crt_bundle.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_rcp_firmware.h"
#include "esp_rcp_ota.h"
#include "esp_rcp_update.h"
#include "esp_spiffs.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs.h"
#include "psa/crypto.h"
#include "sdkconfig.h"

#define TAG "otbr_ota"
#define URL_MAX_LEN 256
#define AUTH_HDR_MAX_LEN 160
#define BEARER_PREFIX "Bearer "
#define OTA_TASK_STACK_SIZE 8192
#define MARK_VALID_CHECK_PERIOD_US (10 * 1000 * 1000LL)
#define MARK_VALID_MIN_UPTIME_US (CONFIG_OTBR_OTA_MARK_VALID_DELAY_S * 1000 * 1000LL)
/* The border router web server uses the default control port (32768). */
#define OTA_HTTPD_CTRL_PORT 32769
#define OTA_LOG_SIZE 4096
#define OTA_LOG_LINE_MAX 200
#define RCP_FW_PARTITION_LABEL "rcp_fw"
#define UPLOAD_BUF_SIZE 4096
#define UPLOAD_MAX_TIMEOUTS 6
#define RESTART_DELAY_US (1500 * 1000LL)

#define KEY_NVS_NAMESPACE "otbr_ota"
#define KEY_NVS_NAME "key_sha256"
#define KEY_SHA256_LEN 64

_Static_assert(sizeof(OTBR_OTA_TOKEN_SHA256) == KEY_SHA256_LEN + 1 || sizeof(OTBR_OTA_TOKEN_SHA256) == 1,
               "OTBR_OTA_TOKEN_SHA256 must be empty or 64 hex characters");

typedef enum {
    OTA_STATE_IDLE,
    OTA_STATE_DOWNLOADING,
    OTA_STATE_RECEIVING,
    OTA_STATE_REBOOTING,
    OTA_STATE_FAILED,
} ota_state_t;

static const char *const s_state_names[] = {"idle", "downloading", "receiving", "rebooting", "failed"};

static atomic_int s_state = OTA_STATE_IDLE;
static char s_last_error[48];
static char s_url[URL_MAX_LEN];
static httpd_handle_t s_server;
static esp_timer_handle_t s_mark_valid_timer;
static esp_timer_handle_t s_restart_timer;

/* Log lines of the update task, served at /ota/log so failures can be diagnosed without a serial console. */
static char s_ota_log[OTA_LOG_SIZE];
static size_t s_ota_log_len;
static portMUX_TYPE s_ota_log_lock = portMUX_INITIALIZER_UNLOCKED;
static TaskHandle_t s_ota_task_handle;
static vprintf_like_t s_prev_vprintf;

/* Everything the firmware logs, served at /log for the builder's live log view. s_dev_log_total counts
 * all bytes ever written, so a client asks for "everything after byte N" and notices dropped output. */
static char s_dev_log[CONFIG_OTBR_DEVICE_LOG_SIZE];
static uint32_t s_dev_log_total;
static char s_log_line[OTA_LOG_LINE_MAX];
static SemaphoreHandle_t s_log_line_mutex;

static void dev_log_append(const char *data, size_t n)
{
    taskENTER_CRITICAL(&s_ota_log_lock);
    for (size_t done = 0; done < n;) {
        size_t pos = s_dev_log_total % sizeof(s_dev_log);
        size_t chunk = MIN(n - done, sizeof(s_dev_log) - pos);
        memcpy(s_dev_log + pos, data + done, chunk);
        s_dev_log_total += chunk;
        done += chunk;
    }
    taskEXIT_CRITICAL(&s_ota_log_lock);
}

static void ota_log_append(const char *data, size_t n)
{
    taskENTER_CRITICAL(&s_ota_log_lock);
    if (s_ota_log_len + n > sizeof(s_ota_log)) {
        size_t drop = s_ota_log_len + n - sizeof(s_ota_log);
        memmove(s_ota_log, s_ota_log + drop, s_ota_log_len - drop);
        s_ota_log_len -= drop;
    }
    memcpy(s_ota_log + s_ota_log_len, data, n);
    s_ota_log_len += n;
    taskEXIT_CRITICAL(&s_ota_log_lock);
}

static int ota_log_vprintf(const char *fmt, va_list args)
{
    /* One shared line buffer keeps the stack cost off every logging task; output that arrives while it is
     * busy (or from contexts that cannot take a mutex) still reaches the console, just not the buffers. */
    if (s_log_line_mutex != NULL && !xPortInIsrContext() && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING &&
        xSemaphoreTake(s_log_line_mutex, pdMS_TO_TICKS(2)) == pdTRUE) {
        va_list copy;
        va_copy(copy, args);
        int len = vsnprintf(s_log_line, sizeof(s_log_line), fmt, copy);
        va_end(copy);
        if (len > 0) {
            size_t n = MIN((size_t)len, sizeof(s_log_line) - 1);
            dev_log_append(s_log_line, n);
            if (s_ota_task_handle != NULL && xTaskGetCurrentTaskHandle() == s_ota_task_handle) {
                ota_log_append(s_log_line, n);
            }
        }
        xSemaphoreGive(s_log_line_mutex);
    }
    return s_prev_vprintf(fmt, args);
}

static void clear_ota_log(void)
{
    taskENTER_CRITICAL(&s_ota_log_lock);
    s_ota_log_len = 0;
    taskEXIT_CRITICAL(&s_ota_log_lock);
}

/* SHA-256 (hex) of the key uploads must present: the one compiled in, else the one stored in NVS. Empty means the
 * router is open and accepts requests without a key. */
static char s_key_sha256[KEY_SHA256_LEN + 1];

static bool is_key_sha256(const char *value)
{
    if (strlen(value) != KEY_SHA256_LEN) {
        return false;
    }
    for (const char *c = value; *c; c++) {
        if (!isxdigit((unsigned char)*c) || isupper((unsigned char)*c)) {
            return false;
        }
    }
    return true;
}

static bool key_compiled_in(void)
{
    return sizeof(OTBR_OTA_TOKEN_SHA256) > 1;
}

static void load_key(void)
{
    nvs_handle_t nvs;
    size_t len = sizeof(s_key_sha256);

    s_key_sha256[0] = '\0';
    if (key_compiled_in()) {
        strlcpy(s_key_sha256, OTBR_OTA_TOKEN_SHA256, sizeof(s_key_sha256));
        return;
    }
    if (nvs_open(KEY_NVS_NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_get_str(nvs, KEY_NVS_NAME, s_key_sha256, &len) != ESP_OK || !is_key_sha256(s_key_sha256)) {
        s_key_sha256[0] = '\0';
    }
    nvs_close(nvs);
}

static bool ota_locked(void)
{
    return s_key_sha256[0] != '\0';
}

static bool sha256_hex(const char *text, char out[KEY_SHA256_LEN + 1])
{
    static const char hex_digits[] = "0123456789abcdef";
    uint8_t hash[32];
    size_t hash_len = 0;

    if (psa_hash_compute(PSA_ALG_SHA_256, (const uint8_t *)text, strlen(text), hash, sizeof(hash), &hash_len) !=
            PSA_SUCCESS ||
        hash_len != sizeof(hash)) {
        return false;
    }
    for (size_t i = 0; i < sizeof(hash); i++) {
        out[2 * i] = hex_digits[hash[i] >> 4];
        out[2 * i + 1] = hex_digits[hash[i] & 0xf];
    }
    out[KEY_SHA256_LEN] = '\0';
    return true;
}

/* Same rule as the builder's ota.key: 32-128 characters of A-Z a-z 0-9 _ - */
static bool valid_key(const char *key)
{
    size_t len = strlen(key);

    if (len < 32 || len > 128) {
        return false;
    }
    for (const char *c = key; *c; c++) {
        if (!isalnum((unsigned char)*c) && *c != '_' && *c != '-') {
            return false;
        }
    }
    return true;
}

/* Stores the key's hash in NVS (or erases it for an empty sha256) and makes it the key requests need. */
static esp_err_t store_key(const char *sha256)
{
    nvs_handle_t nvs;

    ESP_RETURN_ON_ERROR(nvs_open(KEY_NVS_NAMESPACE, NVS_READWRITE, &nvs), TAG, "Failed to open NVS");
    esp_err_t err = sha256[0] ? nvs_set_str(nvs, KEY_NVS_NAME, sha256) : nvs_erase_key(nvs, KEY_NVS_NAME);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        err = ESP_OK;
    }
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    nvs_close(nvs);
    if (err == ESP_OK) {
        strlcpy(s_key_sha256, sha256, sizeof(s_key_sha256));
    }
    return err;
}

static bool token_matches(const char *token)
{
    char actual[KEY_SHA256_LEN + 1];

    if (!sha256_hex(token, actual)) {
        return false;
    }
    uint8_t diff = 0;
    for (size_t i = 0; i < KEY_SHA256_LEN; i++) {
        diff |= (uint8_t)actual[i] ^ (uint8_t)s_key_sha256[i];
    }
    return diff == 0;
}

static bool request_authorized(httpd_req_t *req)
{
    char header[AUTH_HDR_MAX_LEN];
    size_t len = httpd_req_get_hdr_value_len(req, "Authorization");

    if (!ota_locked()) {
        return true;
    }
    if (len == 0 || len >= sizeof(header) ||
        httpd_req_get_hdr_value_str(req, "Authorization", header, sizeof(header)) != ESP_OK ||
        strncmp(header, BEARER_PREFIX, strlen(BEARER_PREFIX)) != 0) {
        return false;
    }
    return token_matches(header + strlen(BEARER_PREFIX));
}

static const char *reset_reason_name(esp_reset_reason_t reason)
{
    switch (reason) {
    case ESP_RST_POWERON:
        return "power-on";
    case ESP_RST_EXT:
        return "external";
    case ESP_RST_SW:
        return "software";
    case ESP_RST_PANIC:
        return "panic";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:
        return "watchdog";
    case ESP_RST_DEEPSLEEP:
        return "deep-sleep";
    case ESP_RST_BROWNOUT:
        return "brownout";
    case ESP_RST_USB:
        return "usb";
    default:
        return "other";
    }
}

static esp_err_t send_status(httpd_req_t *req, const char *http_status)
{
    const esp_app_desc_t *app = esp_app_get_description();
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t img_state;
    bool pending_verify =
        esp_ota_get_state_partition(running, &img_state) == ESP_OK && img_state == ESP_OTA_IMG_PENDING_VERIFY;
    int state = atomic_load(&s_state);
    char rcp_version[100] = "";
    char body[640];

    if (esp_rcp_load_version_in_storage(rcp_version, sizeof(rcp_version)) != ESP_OK) {
        rcp_version[0] = '\0';
    }
    for (char *c = rcp_version; *c; c++) {
        if (*c == '"' || *c == '\\' || (unsigned char)*c < 0x20) {
            *c = ' ';
        }
    }
    snprintf(body, sizeof(body),
             "{\"version\":\"%s\",\"project\":\"%s\",\"idf\":\"%s\",\"built\":\"%s %s\",\"partition\":\"%s\","
             "\"pending_verify\":%s,\"state\":\"%s\",\"error\":\"%s\",\"uptime_s\":%lld,\"reset_reason\":\"%s\","
             "\"rcp\":\"%s\",\"locked\":%s}",
             app->version, app->project_name, app->idf_ver, app->date, app->time, running->label,
             pending_verify ? "true" : "false", s_state_names[state], state == OTA_STATE_FAILED ? s_last_error : "",
             esp_timer_get_time() / 1000000, reset_reason_name(esp_reset_reason()), rcp_version,
             ota_locked() ? "true" : "false");
    httpd_resp_set_status(req, http_status);
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, body);
}

static esp_err_t send_error(httpd_req_t *req, const char *http_status, const char *message)
{
    char body[96];

    snprintf(body, sizeof(body), "{\"error\":\"%s\"}", message);
    httpd_resp_set_status(req, http_status);
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, body);
}

static void ota_task(void *arg)
{
    esp_http_client_config_t config = {
        .url = s_url,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .keep_alive_enable = true,
        .timeout_ms = 30000,
    };

    size_t rcp_total = 0, rcp_used = 0;
    if (esp_spiffs_info(RCP_FW_PARTITION_LABEL, &rcp_total, &rcp_used) == ESP_OK) {
        ESP_LOGI(TAG, "rcp_fw SPIFFS: %u of %u bytes used", (unsigned)rcp_used, (unsigned)rcp_total);
    }
    ESP_LOGI(TAG, "Free heap %u bytes; downloading update from %s", (unsigned)esp_get_free_heap_size(), s_url);
    esp_err_t err = esp_br_http_ota(&config);
    if (err == ESP_OK) {
        atomic_store(&s_state, OTA_STATE_REBOOTING);
        ESP_LOGI(TAG, "Update written, restarting");
        vTaskDelay(pdMS_TO_TICKS(2000));
        esp_restart();
    }
    ESP_LOGE(TAG, "Update failed: %s", esp_err_to_name(err));
    snprintf(s_last_error, sizeof(s_last_error), "%s", esp_err_to_name(err));
    atomic_store(&s_state, OTA_STATE_FAILED);
    s_ota_task_handle = NULL;
    vTaskDelete(NULL);
}

static bool begin_update(ota_state_t next)
{
    int current = atomic_load(&s_state);

    if (current != OTA_STATE_IDLE && current != OTA_STATE_FAILED) {
        return false;
    }
    return atomic_compare_exchange_strong(&s_state, &current, next);
}

static void fail_update(const char *what, esp_err_t err)
{
    ESP_LOGE(TAG, "Update failed: %s (%s)", what, esp_err_to_name(err));
    snprintf(s_last_error, sizeof(s_last_error), "%s: %s", what, esp_err_to_name(err));
    atomic_store(&s_state, OTA_STATE_FAILED);
}

static void restart_cb(void *arg)
{
    esp_restart();
}

/*
 * Streams an image in the ota_with_rcp_image format (RCP bundle followed by the border router app) from the request
 * body into the rcp_fw SPIFFS slot and the next OTA partition.
 */
static esp_err_t receive_image(httpd_req_t *req, const char **what)
{
    esp_err_t ret = ESP_OK;
    esp_rcp_ota_handle_t rcp_handle = 0;
    esp_ota_handle_t host_handle = 0;
    const esp_partition_t *update_partition = NULL;
    uint32_t br_size = 0, br_written = 0;
    size_t remaining = req->content_len, received = 0;
    int timeouts = 0, next_progress = 10;
    char *buf = malloc(UPLOAD_BUF_SIZE);

    *what = "out of memory";
    ESP_GOTO_ON_FALSE(buf != NULL, ESP_ERR_NO_MEM, exit, TAG, "No memory for upload buffer");
    *what = "RCP begin";
    ESP_GOTO_ON_ERROR(esp_rcp_ota_begin(&rcp_handle), exit, TAG, "Failed to begin RCP OTA");

    while (remaining > 0) {
        int len = httpd_req_recv(req, buf, MIN(remaining, UPLOAD_BUF_SIZE));
        if (len == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts <= UPLOAD_MAX_TIMEOUTS) {
            continue;
        }
        *what = "receive";
        ESP_GOTO_ON_FALSE(len > 0, ESP_ERR_TIMEOUT, exit, TAG, "Upload stalled or closed after %u bytes",
                          (unsigned)received);
        timeouts = 0;
        remaining -= len;
        received += len;

        size_t offset = 0;
        if (host_handle == 0) {
            *what = "RCP image";
            ESP_GOTO_ON_ERROR(esp_rcp_ota_receive(rcp_handle, buf, len, &offset), exit, TAG,
                              "Failed to store RCP image");
            if (esp_rcp_ota_get_state(rcp_handle) != ESP_RCP_OTA_STATE_FINISHED) {
                continue;
            }
            br_size = esp_rcp_ota_get_subfile_size(rcp_handle, FILETAG_HOST_FIRMWARE);
            update_partition = esp_ota_get_next_update_partition(NULL);
            *what = "image layout";
            ESP_GOTO_ON_FALSE(br_size > 0 && update_partition != NULL && br_size <= update_partition->size,
                              ESP_ERR_INVALID_SIZE, exit, TAG, "Bad border router size %u", (unsigned)br_size);
            ESP_LOGI(TAG, "RCP image stored; writing %u byte border router app to %s", (unsigned)br_size,
                     update_partition->label);
            *what = "OTA begin";
            ESP_GOTO_ON_ERROR(esp_ota_begin(update_partition, OTA_WITH_SEQUENTIAL_WRITES, &host_handle), exit, TAG,
                              "Failed to begin OTA");
        }
        size_t chunk = MIN((size_t)len - offset, br_size - br_written);
        if (chunk > 0) {
            *what = "OTA write";
            ESP_GOTO_ON_ERROR(esp_ota_write(host_handle, buf + offset, chunk), exit, TAG, "Failed to write app");
            br_written += chunk;
        }
        if (received * 100 / req->content_len >= next_progress) {
            ESP_LOGI(TAG, "Received %u%% (%u bytes)", next_progress, (unsigned)received);
            next_progress += 10;
        }
    }

    *what = "incomplete image";
    ESP_GOTO_ON_FALSE(host_handle != 0 && br_written == br_size, ESP_ERR_INVALID_SIZE, exit, TAG,
                      "Image ended early: app %u of %u bytes", (unsigned)br_written, (unsigned)br_size);
    *what = "app validation";
    ret = esp_ota_end(host_handle);
    host_handle = 0;
    ESP_GOTO_ON_ERROR(ret, exit, TAG, "App image failed validation");
    *what = "RCP submit";
    ret = esp_rcp_ota_end(rcp_handle);
    rcp_handle = 0;
    ESP_GOTO_ON_ERROR(ret, exit, TAG, "Failed to submit RCP image");
    *what = "set boot partition";
    ESP_GOTO_ON_ERROR(esp_ota_set_boot_partition(update_partition), exit, TAG, "Failed to set boot partition");
    ESP_LOGI(TAG, "Update stored; booting %s next", update_partition->label);

exit:
    if (host_handle) {
        esp_ota_abort(host_handle);
    }
    if (rcp_handle) {
        esp_rcp_ota_abort(rcp_handle);
    }
    free(buf);
    return ret;
}

static esp_err_t upload_post_handler(httpd_req_t *req)
{
    const char *what = "";

    if (!request_authorized(req)) {
        return send_error(req, "401 Unauthorized", "invalid or missing bearer token");
    }
    if (req->content_len == 0) {
        return send_error(req, "411 Length Required", "send the image with a Content-Length");
    }
    if (!begin_update(OTA_STATE_RECEIVING)) {
        return send_error(req, "409 Conflict", "an update is already in progress");
    }
    clear_ota_log();
    s_ota_task_handle = xTaskGetCurrentTaskHandle();
    ESP_LOGI(TAG, "Receiving %u byte image; free heap %u", (unsigned)req->content_len,
             (unsigned)esp_get_free_heap_size());
    esp_err_t err = receive_image(req, &what);
    s_ota_task_handle = NULL;
    if (err != ESP_OK) {
        fail_update(what, err);
        return send_error(req, "500 Internal Server Error", s_last_error);
    }
    atomic_store(&s_state, OTA_STATE_REBOOTING);
    esp_timer_start_once(s_restart_timer, RESTART_DELAY_US);
    return send_status(req, "200 OK");
}

/*
 * Panics, watchdog and brownout resets skip shutdown handlers, so only deliberate restarts get here. The RCP updater
 * restarts right after flashing the H2 when a new image carries a different RCP; without this the bootloader would
 * treat that restart as a failed boot and roll the new firmware back.
 */
static void mark_valid_on_shutdown(void)
{
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t img_state;

    if (esp_ota_get_state_partition(running, &img_state) == ESP_OK && img_state == ESP_OTA_IMG_PENDING_VERIFY) {
        esp_ota_mark_app_valid_cancel_rollback();
    }
}

static esp_err_t update_post_handler(httpd_req_t *req)
{
    char url[URL_MAX_LEN];
    size_t received = 0;

    if (!request_authorized(req)) {
        return send_error(req, "401 Unauthorized", "invalid or missing bearer token");
    }
    if (req->content_len == 0 || req->content_len >= sizeof(url)) {
        return send_error(req, "400 Bad Request", "body must be the image URL");
    }
    while (received < req->content_len) {
        int ret = httpd_req_recv(req, url + received, req->content_len - received);
        if (ret == HTTPD_SOCK_ERR_TIMEOUT) {
            continue;
        }
        if (ret <= 0) {
            return ESP_FAIL;
        }
        received += ret;
    }
    url[received] = '\0';
    while (received > 0 && isspace((unsigned char)url[received - 1])) {
        url[--received] = '\0';
    }
    if (strncmp(url, "http://", 7) != 0 && strncmp(url, "https://", 8) != 0) {
        return send_error(req, "400 Bad Request", "URL must start with http:// or https://");
    }
    if (!begin_update(OTA_STATE_DOWNLOADING)) {
        return send_error(req, "409 Conflict", "an update is already in progress");
    }
    strlcpy(s_url, url, sizeof(s_url));
    clear_ota_log();
    if (xTaskCreate(ota_task, "otbr_ota", OTA_TASK_STACK_SIZE, NULL, 5, &s_ota_task_handle) != pdPASS) {
        s_ota_task_handle = NULL;
        snprintf(s_last_error, sizeof(s_last_error), "task create failed");
        atomic_store(&s_state, OTA_STATE_FAILED);
        return send_error(req, "500 Internal Server Error", "failed to start update task");
    }
    return send_status(req, "202 Accepted");
}

static esp_err_t status_get_handler(httpd_req_t *req)
{
    return send_status(req, "200 OK");
}

static esp_err_t log_get_handler(httpd_req_t *req)
{
    char *copy = malloc(OTA_LOG_SIZE);
    if (copy == NULL) {
        return httpd_resp_send_500(req);
    }
    taskENTER_CRITICAL(&s_ota_log_lock);
    size_t len = s_ota_log_len;
    memcpy(copy, s_ota_log, len);
    taskEXIT_CRITICAL(&s_ota_log_lock);
    httpd_resp_set_type(req, "text/plain");
    esp_err_t err = httpd_resp_send(req, copy, len);
    free(copy);
    return err;
}

/* GET /log?since=N: log output after byte N. X-Log-Next is the offset to ask for next time; X-Log-Start is the
 * oldest byte still buffered (N below it means output was dropped, N above X-Log-Next means a reboot). */
static esp_err_t device_log_get_handler(httpd_req_t *req)
{
    char query[32];
    char value[16];
    char next_hdr[16];
    char start_hdr[16];
    uint32_t since = 0;

    if (!request_authorized(req)) {
        return send_error(req, "401 Unauthorized", "invalid or missing bearer token");
    }
    if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK &&
        httpd_query_key_value(query, "since", value, sizeof(value)) == ESP_OK) {
        since = strtoul(value, NULL, 10);
    }
    char *copy = malloc(sizeof(s_dev_log));
    if (copy == NULL) {
        return httpd_resp_send_500(req);
    }
    taskENTER_CRITICAL(&s_ota_log_lock);
    uint32_t total = s_dev_log_total;
    uint32_t start = total > sizeof(s_dev_log) ? total - sizeof(s_dev_log) : 0;
    if (since < start || since > total) {
        since = start;
    }
    size_t len = total - since;
    size_t pos = since % sizeof(s_dev_log);
    size_t first = MIN(len, sizeof(s_dev_log) - pos);
    memcpy(copy, s_dev_log + pos, first);
    memcpy(copy + first, s_dev_log, len - first);
    taskEXIT_CRITICAL(&s_ota_log_lock);

    snprintf(next_hdr, sizeof(next_hdr), "%" PRIu32, total);
    snprintf(start_hdr, sizeof(start_hdr), "%" PRIu32, start);
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "X-Log-Next", next_hdr);
    httpd_resp_set_hdr(req, "X-Log-Start", start_hdr);
    esp_err_t err = httpd_resp_send(req, copy, len);
    free(copy);
    return err;
}

/* POST /ota/key: the body is the new key. Open routers take it from anyone (that is how they get adopted); locked
 * ones need the current key, so the key can be rotated. Only the key's SHA-256 is stored. */
static esp_err_t key_post_handler(httpd_req_t *req)
{
    char key[129];
    char sha256[KEY_SHA256_LEN + 1];
    size_t received = 0;

    if (key_compiled_in()) {
        return send_error(req, "409 Conflict", "the key is compiled into this firmware");
    }
    if (!request_authorized(req)) {
        return send_error(req, "401 Unauthorized", "invalid or missing bearer token");
    }
    if (req->content_len == 0 || req->content_len >= sizeof(key)) {
        return send_error(req, "400 Bad Request", "body must be the new key");
    }
    while (received < req->content_len) {
        int ret = httpd_req_recv(req, key + received, req->content_len - received);
        if (ret == HTTPD_SOCK_ERR_TIMEOUT) {
            continue;
        }
        if (ret <= 0) {
            return ESP_FAIL;
        }
        received += ret;
    }
    key[received] = '\0';
    while (received > 0 && isspace((unsigned char)key[received - 1])) {
        key[--received] = '\0';
    }
    if (!valid_key(key)) {
        return send_error(req, "400 Bad Request", "key must be 32-128 characters of A-Z a-z 0-9 _ -");
    }
    if (!sha256_hex(key, sha256) || store_key(sha256) != ESP_OK) {
        return send_error(req, "500 Internal Server Error", "failed to store the key");
    }
    ESP_LOGI(TAG, "OTA key set; the OTA endpoint now needs it");
    return send_status(req, "200 OK");
}

/* DELETE /ota/key: with the current key, forget it and open the router again. */
static esp_err_t key_delete_handler(httpd_req_t *req)
{
    if (key_compiled_in()) {
        return send_error(req, "409 Conflict", "the key is compiled into this firmware");
    }
    if (!ota_locked()) {
        return send_status(req, "200 OK");
    }
    if (!request_authorized(req)) {
        return send_error(req, "401 Unauthorized", "invalid or missing bearer token");
    }
    if (store_key("") != ESP_OK) {
        return send_error(req, "500 Internal Server Error", "failed to remove the key");
    }
    ESP_LOGW(TAG, "OTA key removed: anyone on the network can install firmware until a key is set");
    return send_status(req, "200 OK");
}

static void mark_valid_check(void *arg)
{
    if (esp_timer_get_time() < MARK_VALID_MIN_UPTIME_US || !esp_br_web_is_server_started()) {
        return;
    }
    esp_err_t err = esp_ota_mark_app_valid_cancel_rollback();
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "New firmware marked valid; rollback cancelled");
    } else {
        ESP_LOGE(TAG, "Failed to mark firmware valid: %s", esp_err_to_name(err));
    }
    esp_timer_stop(s_mark_valid_timer);
}

static esp_err_t start_mark_valid_check(void)
{
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t img_state;

    if (esp_ota_get_state_partition(running, &img_state) != ESP_OK || img_state != ESP_OTA_IMG_PENDING_VERIFY) {
        return ESP_OK;
    }
    ESP_LOGW(TAG, "Running new firmware from %s; it rolls back on reboot unless healthy for %ds", running->label,
             CONFIG_OTBR_OTA_MARK_VALID_DELAY_S);
    const esp_timer_create_args_t args = {.callback = mark_valid_check, .name = "otbr_ota_valid"};
    ESP_RETURN_ON_ERROR(esp_timer_create(&args, &s_mark_valid_timer), TAG, "Failed to create rollback timer");
    return esp_timer_start_periodic(s_mark_valid_timer, MARK_VALID_CHECK_PERIOD_US);
}

esp_err_t otbr_ota_init(void)
{
    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    const httpd_uri_t status_uri = {.uri = "/ota/status", .method = HTTP_GET, .handler = status_get_handler};
    const httpd_uri_t update_uri = {.uri = "/ota/update", .method = HTTP_POST, .handler = update_post_handler};
    const httpd_uri_t log_uri = {.uri = "/ota/log", .method = HTTP_GET, .handler = log_get_handler};
    const httpd_uri_t upload_uri = {.uri = "/ota/upload", .method = HTTP_POST, .handler = upload_post_handler};
    const httpd_uri_t device_log_uri = {.uri = "/log", .method = HTTP_GET, .handler = device_log_get_handler};
    const httpd_uri_t key_post_uri = {.uri = "/ota/key", .method = HTTP_POST, .handler = key_post_handler};
    const httpd_uri_t key_delete_uri = {.uri = "/ota/key", .method = HTTP_DELETE, .handler = key_delete_handler};
    const esp_timer_create_args_t restart_args = {.callback = restart_cb, .name = "otbr_ota_restart"};

    load_key();
    if (!ota_locked()) {
        ESP_LOGW(TAG, "No OTA key set: anyone on the network can install firmware until the router is adopted");
    }
    ESP_RETURN_ON_ERROR(start_mark_valid_check(), TAG, "Failed to start rollback health check");
    ESP_RETURN_ON_ERROR(esp_register_shutdown_handler(mark_valid_on_shutdown), TAG, "Failed to add shutdown hook");
    ESP_RETURN_ON_ERROR(esp_timer_create(&restart_args, &s_restart_timer), TAG, "Failed to create restart timer");
    s_log_line_mutex = xSemaphoreCreateMutex();
    ESP_RETURN_ON_FALSE(s_log_line_mutex != NULL, ESP_ERR_NO_MEM, TAG, "Failed to create log mutex");
    s_prev_vprintf = esp_log_set_vprintf(ota_log_vprintf);

    config.server_port = CONFIG_OTBR_OTA_PORT;
    config.ctrl_port = OTA_HTTPD_CTRL_PORT;
    config.max_uri_handlers = 7;
    config.max_open_sockets = 3;
    config.lru_purge_enable = true;
    /* Uploads are written to flash from the server task itself. */
    config.stack_size = 8192;
    config.recv_wait_timeout = 10;
    ESP_RETURN_ON_ERROR(httpd_start(&s_server, &config), TAG, "Failed to start OTA server");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &status_uri), TAG, "Failed to register /ota/status");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &update_uri), TAG, "Failed to register /ota/update");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &log_uri), TAG, "Failed to register /ota/log");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &upload_uri), TAG, "Failed to register /ota/upload");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &device_log_uri), TAG, "Failed to register /log");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &key_post_uri), TAG, "Failed to register POST /ota/key");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_server, &key_delete_uri), TAG,
                        "Failed to register DELETE /ota/key");
    ESP_LOGI(TAG, "OTA endpoint listening on port %d", CONFIG_OTBR_OTA_PORT);
    return ESP_OK;
}
