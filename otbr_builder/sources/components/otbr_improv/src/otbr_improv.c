#include "otbr_improv.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "sdkconfig.h"

#if CONFIG_OTBR_IMPROV && (CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG || CONFIG_ESP_CONSOLE_UART_DEFAULT || \
                           CONFIG_ESP_CONSOLE_UART_CUSTOM)
#define IMPROV_SUPPORTED 1
#else
#define IMPROV_SUPPORTED 0
#endif

#if IMPROV_SUPPORTED

#include "esp_app_desc.h"
#include "esp_br_wifi_config.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"

#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#else
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#endif

#define TAG "otbr_improv"

// Improv serial, version 1: https://www.improv-wifi.com/serial/
#define IMPROV_VERSION 0x01
#define TYPE_CURRENT_STATE 0x01
#define TYPE_ERROR_STATE 0x02
#define TYPE_RPC_COMMAND 0x03
#define TYPE_RPC_RESULT 0x04

#define STATE_READY 0x02
#define STATE_PROVISIONING 0x03
#define STATE_PROVISIONED 0x04

#define ERROR_NONE 0x00
#define ERROR_INVALID_RPC 0x01
#define ERROR_UNKNOWN_RPC 0x02
#define ERROR_UNABLE_TO_CONNECT 0x03
#define ERROR_UNKNOWN 0xFF

#define CMD_WIFI_SETTINGS 0x01
#define CMD_GET_CURRENT_STATE 0x02
#define CMD_GET_DEVICE_INFO 0x03
#define CMD_GET_WIFI_NETWORKS 0x04

#define HEADER "IMPROV"
#define HEADER_LEN 6
// Header, version, type, length, up to 255 data bytes, checksum.
#define FRAME_MAX (HEADER_LEN + 3 + 255 + 1)

#define CONNECT_TIMEOUT_MS 30000
#define PORTAL_WAIT_MS 10000

static bool s_wanted;
static bool s_installed_driver;
static uint8_t s_state = STATE_READY;
static void (*s_start_console)(void);
static char s_url[32];

static bool port_open(void)
{
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    if (!usb_serial_jtag_is_driver_installed()) {
        usb_serial_jtag_driver_config_t config = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
        if (usb_serial_jtag_driver_install(&config) != ESP_OK) {
            return false;
        }
        usb_serial_jtag_vfs_use_driver();
        s_installed_driver = true;
    }
#else
    if (!uart_is_driver_installed(CONFIG_ESP_CONSOLE_UART_NUM)) {
        if (uart_driver_install(CONFIG_ESP_CONSOLE_UART_NUM, 512, 0, 0, NULL, 0) != ESP_OK) {
            return false;
        }
        uart_vfs_dev_use_driver(CONFIG_ESP_CONSOLE_UART_NUM);
        s_installed_driver = true;
    }
#endif
    return true;
}

static void port_close(void)
{
    if (!s_installed_driver) {
        return;
    }
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(500));
    usb_serial_jtag_vfs_use_nonblocking();
    usb_serial_jtag_driver_uninstall();
#else
    uart_wait_tx_done(CONFIG_ESP_CONSOLE_UART_NUM, pdMS_TO_TICKS(500));
    uart_vfs_dev_use_nonblocking(CONFIG_ESP_CONSOLE_UART_NUM);
    uart_driver_delete(CONFIG_ESP_CONSOLE_UART_NUM);
#endif
    s_installed_driver = false;
}

static int port_read_byte(uint8_t *byte, TickType_t wait)
{
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    return usb_serial_jtag_read_bytes(byte, 1, wait);
#else
    return uart_read_bytes(CONFIG_ESP_CONSOLE_UART_NUM, byte, 1, wait);
#endif
}

static void port_write(const uint8_t *data, size_t len)
{
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    usb_serial_jtag_write_bytes(data, len, pdMS_TO_TICKS(500));
#else
    uart_write_bytes(CONFIG_ESP_CONSOLE_UART_NUM, data, len);
#endif
}

static void send_packet(uint8_t type, const uint8_t *data, uint8_t len)
{
    uint8_t frame[FRAME_MAX + 1];
    size_t n = HEADER_LEN;
    memcpy(frame, HEADER, HEADER_LEN);
    frame[n++] = IMPROV_VERSION;
    frame[n++] = type;
    frame[n++] = len;
    memcpy(frame + n, data, len);
    n += len;
    uint8_t checksum = 0;
    for (size_t i = 0; i < n; i++) {
        checksum += frame[i];
    }
    frame[n++] = checksum;
    frame[n++] = '\n';
    port_write(frame, n);
}

static void send_state(uint8_t state)
{
    s_state = state;
    send_packet(TYPE_CURRENT_STATE, &state, 1);
}

static void send_error(uint8_t error)
{
    send_packet(TYPE_ERROR_STATE, &error, 1);
}

static void send_result(uint8_t command, const char *const *strings, size_t count)
{
    uint8_t data[255];
    size_t n = 2;
    for (size_t i = 0; i < count; i++) {
        size_t len = strlen(strings[i]);
        if (n + 1 + len > sizeof(data)) {
            break;
        }
        data[n++] = (uint8_t)len;
        memcpy(data + n, strings[i], len);
        n += len;
    }
    data[0] = command;
    data[1] = (uint8_t)(n - 2);
    send_packet(TYPE_RPC_RESULT, data, (uint8_t)n);
}

static void send_url(uint8_t command)
{
    const char *urls[] = {s_url};
    send_result(command, urls, s_url[0] ? 1 : 0);
}

static void send_device_info(void)
{
    char name[64];
    strlcpy(name, CONFIG_OTBR_DEVICE_NAME, sizeof(name));
    if (!name[0] && esp_br_wifi_config_get_softap_info(name, sizeof(name), NULL, 0) != ESP_OK) {
        strlcpy(name, "ESP Thread Border Router", sizeof(name));
    }
    const char *info[] = {"esp-otbr-builder", esp_app_get_description()->version, CONFIG_IDF_TARGET, name};
    send_result(CMD_GET_DEVICE_INFO, info, 4);
}

static void send_network(const char *ssid, int8_t rssi, bool secured, void *ctx)
{
    if (!ssid[0]) {
        return;
    }
    char rssi_text[8];
    snprintf(rssi_text, sizeof(rssi_text), "%d", rssi);
    const char *network[] = {ssid, rssi_text, secured ? "YES" : "NO"};
    send_result(CMD_GET_WIFI_NETWORKS, network, 3);
}

static void send_networks(void)
{
    if (esp_br_wifi_config_scan(send_network, NULL) != ESP_OK) {
        send_error(ERROR_UNKNOWN);
        return;
    }
    send_result(CMD_GET_WIFI_NETWORKS, NULL, 0);
}

static bool wait_for_ip(void)
{
    for (int waited = 0; waited < CONNECT_TIMEOUT_MS; waited += 250) {
        esp_netif_t *sta = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
        esp_netif_ip_info_t ip;
        if (sta && esp_netif_get_ip_info(sta, &ip) == ESP_OK && ip.ip.addr != 0) {
            snprintf(s_url, sizeof(s_url), "http://" IPSTR "/", IP2STR(&ip.ip));
            return true;
        }
        vTaskDelay(pdMS_TO_TICKS(250));
    }
    return false;
}

static void set_wifi(const uint8_t *args, uint8_t len)
{
    char ssid[33];
    char password[65];
    if (len < 2 || args[0] == 0 || args[0] >= sizeof(ssid) || 1 + args[0] + 1 > len) {
        send_error(ERROR_INVALID_RPC);
        return;
    }
    uint8_t ssid_len = args[0];
    uint8_t password_len = args[1 + ssid_len];
    if (password_len >= sizeof(password) || 2 + ssid_len + password_len > len) {
        send_error(ERROR_INVALID_RPC);
        return;
    }
    memcpy(ssid, args + 1, ssid_len);
    ssid[ssid_len] = '\0';
    memcpy(password, args + 2 + ssid_len, password_len);
    password[password_len] = '\0';

    send_error(ERROR_NONE);
    send_state(STATE_PROVISIONING);
    for (int waited = 0; !esp_br_wifi_config_is_active() && waited < PORTAL_WAIT_MS; waited += 100) {
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    if (esp_br_wifi_config_submit(ssid, password) != ESP_OK) {
        send_error(ERROR_UNKNOWN);
        send_state(STATE_READY);
        return;
    }
    if (!wait_for_ip()) {
        send_error(ERROR_UNABLE_TO_CONNECT);
        send_state(STATE_READY);
        return;
    }
    send_state(STATE_PROVISIONED);
    send_url(CMD_WIFI_SETTINGS);
}

static void handle_rpc(const uint8_t *data, uint8_t len)
{
    if (len < 2 || data[1] != len - 2) {
        send_error(ERROR_INVALID_RPC);
        return;
    }
    switch (data[0]) {
    case CMD_WIFI_SETTINGS:
        set_wifi(data + 2, data[1]);
        break;
    case CMD_GET_CURRENT_STATE:
        send_state(s_state);
        if (s_state == STATE_PROVISIONED) {
            send_url(CMD_GET_CURRENT_STATE);
        }
        break;
    case CMD_GET_DEVICE_INFO:
        send_device_info();
        break;
    case CMD_GET_WIFI_NETWORKS:
        send_networks();
        break;
    default:
        send_error(ERROR_UNKNOWN_RPC);
        break;
    }
}

static void improv_task(void *arg)
{
    uint8_t frame[FRAME_MAX];
    size_t n = 0;
    bool portal_seen = false;

    while (s_state != STATE_PROVISIONED) {
        if (esp_br_wifi_config_is_active()) {
            portal_seen = true;
        } else if (portal_seen && s_state == STATE_READY) {
            break; // Set up through the SoftAP portal.
        }
        uint8_t byte;
        if (port_read_byte(&byte, pdMS_TO_TICKS(100)) != 1) {
            continue;
        }
        if (n < HEADER_LEN) {
            if (byte == (uint8_t)HEADER[n]) {
                frame[n++] = byte;
            } else {
                n = byte == (uint8_t)HEADER[0] ? 1 : 0;
                frame[0] = byte;
            }
            continue;
        }
        frame[n++] = byte;
        if (n < HEADER_LEN + 3 || n < HEADER_LEN + 3 + frame[HEADER_LEN + 2] + 1u) {
            continue;
        }
        uint8_t checksum = 0;
        for (size_t i = 0; i < n - 1; i++) {
            checksum += frame[i];
        }
        if (frame[HEADER_LEN] != IMPROV_VERSION || checksum != frame[n - 1]) {
            send_error(ERROR_INVALID_RPC);
        } else if (frame[HEADER_LEN + 1] == TYPE_RPC_COMMAND) {
            handle_rpc(frame + HEADER_LEN + 3, frame[HEADER_LEN + 2]);
        }
        n = 0;
    }

    vTaskDelay(pdMS_TO_TICKS(500));
    port_close();
    ESP_LOGI(TAG, "Wi-Fi is set up; starting the serial console");
    s_start_console();
    vTaskDelete(NULL);
}

static bool wifi_stored(void)
{
    nvs_handle_t handle;
    if (nvs_open("wifi_config", NVS_READONLY, &handle) != ESP_OK) {
        return false;
    }
    size_t len = 0;
    bool stored = nvs_get_str(handle, "ssid", NULL, &len) == ESP_OK && len > 1;
    nvs_close(handle);
    return stored;
}

esp_err_t otbr_improv_init(void)
{
    s_wanted = !wifi_stored();
    return ESP_OK;
}

bool esp_br_console_takeover(void (*start_console)(void))
{
    if (!s_wanted || !port_open()) {
        return false;
    }
    s_start_console = start_console;
    if (xTaskCreate(improv_task, "otbr_improv", 4096, NULL, 5, NULL) != pdPASS) {
        port_close();
        return false;
    }
    ESP_LOGI(TAG, "No Wi-Fi set up: listening for Improv serial until Wi-Fi is configured");
    return true;
}

#else

esp_err_t otbr_improv_init(void)
{
    return ESP_OK;
}

bool esp_br_console_takeover(void (*start_console)(void))
{
    return false;
}

#endif
