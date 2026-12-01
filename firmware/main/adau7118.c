// ADAU7118 8-channel PDM-to-TDM converter: minimal I2C driver.
// Register addresses, reset values and bit fields are from the ADAU7118 data sheet (Rev. A), register map tables.
#include "adau7118.h"

#include "esp_check.h"
#include "esp_log.h"

#define REG_VENDOR_ID 0x00   // reads 0x41
#define REG_DEVICE_ID1 0x01  // reads 0x71
#define REG_DEVICE_ID2 0x02  // reads 0x18
#define REG_ENABLES 0x04     // reset 0x3F: both PDM clocks and all four channel pairs on
#define REG_DEC_CLK_MAP 0x05 // reset 0xC0: 64x decimation, DAT0/1 on CLK0, DAT2/3 on CLK1
#define REG_HPF 0x06         // reset 0xD0: bit0 enables the DC-blocking high-pass
#define REG_SPT_CTRL1 0x07   // [6] tri-state unused slots, [5:4] slot width (01 = 16 BCLK), [3:1] format, [0] 1 = TDM
#define REG_SPT_C0 0x09      // one register per channel: [7:4] TDM slot, [0] drive enable
#define REG_RESETS 0x12

static const char *TAG = "adau7118";

static esp_err_t wr(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t val)
{
    const uint8_t buf[2] = {reg, val};
    return i2c_master_transmit(dev, buf, sizeof buf, 100);
}

static esp_err_t rd(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *val)
{
    return i2c_master_transmit_receive(dev, &reg, 1, val, 1, 100);
}

esp_err_t adau7118_init(i2c_master_bus_handle_t bus, uint8_t addr, uint8_t first_slot, i2c_master_dev_handle_t *out)
{
    const i2c_device_config_t cfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = addr, .scl_speed_hz = 400000};
    i2c_master_dev_handle_t dev;
    ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &cfg, &dev), TAG, "add device 0x%02X", addr);

    uint8_t id[3] = {0};
    for (int i = 0; i < 3; i++) {
        ESP_RETURN_ON_ERROR(rd(dev, REG_VENDOR_ID + i, &id[i]), TAG, "0x%02X does not answer", addr);
    }
    ESP_RETURN_ON_FALSE(id[0] == 0x41 && id[1] == 0x71 && id[2] == 0x18, ESP_ERR_NOT_FOUND, TAG,
                        "0x%02X: unexpected ID %02X %02X %02X", addr, id[0], id[1], id[2]);

    // Move this device's 8 channels to their slots FIRST. Out of reset both converters claim slots 0-7.
    for (int ch = 0; ch < 8; ch++) {
        ESP_RETURN_ON_ERROR(wr(dev, REG_SPT_C0 + ch, (uint8_t)(((first_slot + ch) << 4) | 0x01)), TAG, "slot map");
    }
    // TDM, 16-bit slots, data delayed one BCLK after FSYNC (reset format), tri-state outside own slots.
    ESP_RETURN_ON_ERROR(wr(dev, REG_SPT_CTRL1, 0x51), TAG, "spt_ctrl1");
    ESP_RETURN_ON_ERROR(wr(dev, REG_DEC_CLK_MAP, 0xC0), TAG, "dec ratio");   // PDM clock = 64 x fs
    ESP_RETURN_ON_ERROR(wr(dev, REG_HPF, 0xD1), TAG, "hpf");                 // DC blocker on, default corner
    ESP_RETURN_ON_ERROR(wr(dev, REG_ENABLES, 0x3F), TAG, "enables");
    ESP_LOGI(TAG, "0x%02X ready, slots %u-%u", addr, first_slot, first_slot + 7);
    if (out) {
        *out = dev;
    }
    return ESP_OK;
}
