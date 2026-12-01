idf_component_register(SRCS "main.c" "adau7118.c" INCLUDE_DIRS "."
                       REQUIRES esp_driver_i2s esp_driver_i2c esp_driver_gpio esp_wifi esp_event esp_netif esp_timer nvs_flash lwip)
