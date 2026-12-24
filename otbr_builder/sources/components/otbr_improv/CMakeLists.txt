idf_component_register(SRCS "src/otbr_improv.c"
                       INCLUDE_DIRS "include"
                       PRIV_REQUIRES esp_app_format esp_driver_uart esp_driver_usb_serial_jtag esp_netif
                                     esp_wifi freertos nvs_flash)

if(CONFIG_OTBR_IMPROV)
    idf_component_optional_requires(PRIVATE esp_ot_br_server)
endif()
