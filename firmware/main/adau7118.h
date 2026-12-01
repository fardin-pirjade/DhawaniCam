#pragma once
#include <stdint.h>

#include "driver/i2c_master.h"
#include "esp_err.h"

// Probe one ADAU7118, check its ID and map its eight channels to TDM slots first_slot..first_slot+7
// (16-bit slots, tri-stated elsewhere so two devices can share one SDATA line as TDM-16).
esp_err_t adau7118_init(i2c_master_bus_handle_t bus, uint8_t addr, uint8_t first_slot, i2c_master_dev_handle_t *out);
