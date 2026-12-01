// DhwaniCam firmware: 16 synchronous microphone channels -> UDP.
//
//   16 x SPH0641LU4H-1 (PDM)  ->  2 x ADAU7118 (PDM -> TDM-16)  ->  ESP32-S3 I2S0 (TDM master, RX)  ->  Wi-Fi UDP
//
// Clock plan (all integer dividers, so the PDM clock has no fractional-divider jitter):
//   160 MHz PLL / 5 = 32 MHz MCLK (internal) / 4 = 8 MHz BCLK = 256 x fs  ->  fs = 31 250 Hz
//   ADAU7118 derives PDM_CLK = 64 x fs = 2.0 MHz, inside the microphone's 1.024-2.475 MHz standard mode.
//
// Wire format, little endian, one datagram = 16-byte header + 45 frames x 16 ch x int16 = 1456 bytes:
//   u32 magic 'DHWN' | u32 seq | u32 first_frame_index | u16 n_frames | u8 n_channels | u8 flags (bit0: I2S overrun)
//
// The host says hello ("DHWN" to UDP port 5005) once a second; the board streams back to whoever said hello last
// and stops after 5 s of silence. No IP addresses are compiled in.
//
// STATUS: compiles against ESP-IDF v5.3.2. Not yet run on hardware. See docs/BRINGUP.md for the checks to do first.
#include <fcntl.h>
#include <inttypes.h>
#include <string.h>

#include "adau7118.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_tdm.h"
#include "esp_check.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"

#define PIN_BCLK GPIO_NUM_4
#define PIN_FSYNC GPIO_NUM_5
#define PIN_SDATA GPIO_NUM_6
#define PIN_PDM_EN GPIO_NUM_7
#define PIN_SDA GPIO_NUM_15
#define PIN_SCL GPIO_NUM_16
#define PIN_LED GPIO_NUM_17

#define FS_HZ 31250
#define N_CH 16
#define FRAMES_PER_PKT 45
#define PAYLOAD_BYTES (FRAMES_PER_PKT * N_CH * sizeof(int16_t))
#define UDP_PORT 5005
#define MAGIC 0x4E574844u // 'D','H','W','N' little endian
#define HOST_TIMEOUT_US (5 * 1000 * 1000)

typedef struct __attribute__((packed)) {
    uint32_t magic;
    uint32_t seq;
    uint32_t first_frame;
    uint16_t n_frames;
    uint8_t n_ch;
    uint8_t flags;
    int16_t pcm[FRAMES_PER_PKT * N_CH];
} packet_t;
_Static_assert(sizeof(packet_t) == 1456, "one datagram must fit a 1500-byte MTU without fragmentation");

static const char *TAG = "dhwani";
static EventGroupHandle_t s_ev;
#define EV_GOT_IP BIT0
static volatile bool s_overrun;
static i2s_chan_handle_t s_rx;

static void on_net(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_START || id == WIFI_EVENT_STA_DISCONNECTED)) {
        xEventGroupClearBits(s_ev, EV_GOT_IP);
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ESP_LOGI(TAG, "ip " IPSTR, IP2STR(&((ip_event_got_ip_t *)data)->ip_info.ip));
        xEventGroupSetBits(s_ev, EV_GOT_IP);
    }
}

static void wifi_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_net, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_net, NULL));
    wifi_config_t cfg = {.sta = {.ssid = CONFIG_DHWANI_WIFI_SSID, .password = CONFIG_DHWANI_WIFI_PASSWORD}};
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE)); // modem sleep would stall an 8 Mbit/s stream
}

static bool IRAM_ATTR on_overrun(i2s_chan_handle_t h, i2s_event_data_t *e, void *ctx)
{
    s_overrun = true;
    return false;
}

static esp_err_t audio_start(void)
{
    // 1. Converters held in reset (R10 pulls EN low until this pin is driven).
    gpio_config_t io = {.pin_bit_mask = BIT64(PIN_PDM_EN) | BIT64(PIN_LED), .mode = GPIO_MODE_OUTPUT};
    gpio_config(&io);
    gpio_set_level(PIN_PDM_EN, 0);

    // 2. TDM-16 receiver, ESP32 is the clock master. Clocks stay off until i2s_channel_enable().
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_frame_num = 2 * FRAMES_PER_PKT; // 2880 bytes per DMA buffer (limit is 4092)
    chan.dma_desc_num = 8;
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan, NULL, &s_rx), TAG, "i2s channel");
    i2s_tdm_config_t tdm = {
        .clk_cfg = {.sample_rate_hz = FS_HZ, .clk_src = I2S_CLK_SRC_DEFAULT, .mclk_multiple = 1024},
        // FSYNC: positive pulse one slot long, MSB one BCLK after its rising edge (ADAU7118 reset format).
        .slot_cfg = I2S_TDM_PCM_LONG_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO, 0xFFFF),
        .gpio_cfg = {.mclk = I2S_GPIO_UNUSED, .bclk = PIN_BCLK, .ws = PIN_FSYNC, .dout = I2S_GPIO_UNUSED, .din = PIN_SDATA},
    };
    tdm.slot_cfg.total_slot = N_CH;
    ESP_RETURN_ON_ERROR(i2s_channel_init_tdm_mode(s_rx, &tdm), TAG, "tdm init");
    const i2s_event_callbacks_t cbs = {.on_recv_q_ovf = on_overrun};
    i2s_channel_register_event_callback(s_rx, &cbs, NULL);

    // 3. Release reset, then give each converter its slots over I2C BEFORE any bit clock exists,
    //    so the two never drive SDATA in the same slot (R8/R9 limit the current if they ever do).
    gpio_set_level(PIN_PDM_EN, 1);
    vTaskDelay(pdMS_TO_TICKS(20));
    const i2c_master_bus_config_t bus_cfg = {.i2c_port = I2C_NUM_0, .sda_io_num = PIN_SDA, .scl_io_num = PIN_SCL,
                                             .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7};
    i2c_master_bus_handle_t bus;
    ESP_RETURN_ON_ERROR(i2c_new_master_bus(&bus_cfg, &bus), TAG, "i2c bus");
    ESP_RETURN_ON_ERROR(adau7118_init(bus, 0x17, 8, NULL), TAG, "U7"); // far converter first: frees slots 0-7
    ESP_RETURN_ON_ERROR(adau7118_init(bus, 0x14, 0, NULL), TAG, "U6");

    // 4. Start clocks. ADAU7118 needs 64 frames, the microphones up to 50 ms: discard the first 200 ms.
    ESP_RETURN_ON_ERROR(i2s_channel_enable(s_rx), TAG, "enable");
    static int16_t scrap[FRAMES_PER_PKT * N_CH];
    size_t n;
    for (int i = 0; i < FS_HZ / FRAMES_PER_PKT / 5; i++) {
        i2s_channel_read(s_rx, scrap, sizeof scrap, &n, portMAX_DELAY);
    }
    return ESP_OK;
}

static void stream_task(void *arg)
{
    static packet_t pkt;
    struct sockaddr_in host = {0}, me = {.sin_family = AF_INET, .sin_port = htons(UDP_PORT), .sin_addr.s_addr = htonl(INADDR_ANY)};
    int64_t last_hello = 0;
    uint32_t seq = 0, frame = 0, dropped = 0;

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    bind(sock, (struct sockaddr *)&me, sizeof me);
    fcntl(sock, F_SETFL, O_NONBLOCK);

    pkt.magic = MAGIC;
    pkt.n_frames = FRAMES_PER_PKT;
    pkt.n_ch = N_CH;
    for (;;) {
        size_t got = 0;
        if (i2s_channel_read(s_rx, pkt.pcm, PAYLOAD_BYTES, &got, portMAX_DELAY) != ESP_OK || got != PAYLOAD_BYTES) {
            continue;
        }
        pkt.first_frame = frame;
        frame += FRAMES_PER_PKT; // keeps counting while nobody listens, so the host can see gaps
        if ((frame / FRAMES_PER_PKT) % 64 == 0) { // ~11 times a second: look for a hello
            uint32_t word = 0;
            struct sockaddr_in from;
            socklen_t len = sizeof from;
            while (recvfrom(sock, &word, sizeof word, 0, (struct sockaddr *)&from, &len) == sizeof word) {
                if (word == MAGIC) {
                    host = from;
                    last_hello = esp_timer_get_time();
                }
            }
            bool live = last_hello && esp_timer_get_time() - last_hello < HOST_TIMEOUT_US;
            if (!live) {
                host.sin_port = 0;
            }
            gpio_set_level(PIN_LED, live ? 1 : (frame / FRAMES_PER_PKT / 64) & 1);
            if (dropped && (seq & 0x3FF) == 0) {
                ESP_LOGW(TAG, "%" PRIu32 " datagrams dropped by the network stack so far", dropped);
            }
        }
        if (!host.sin_port || !(xEventGroupGetBits(s_ev) & EV_GOT_IP)) {
            continue;
        }
        pkt.seq = seq++;
        pkt.flags = s_overrun ? 1 : 0;
        s_overrun = false;
        if (sendto(sock, &pkt, sizeof pkt, 0, (struct sockaddr *)&host, sizeof host) < 0) {
            dropped++; // ENOMEM when Wi-Fi cannot keep up: drop, never block the capture
        }
    }
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    }
    s_ev = xEventGroupCreate();
    if (audio_start() != ESP_OK) {
        ESP_LOGE(TAG, "audio front end failed to start; check I2C wiring and the 1.8 V / 3.3 V rails");
        for (;;) { // fast blink = hardware fault
            gpio_set_level(PIN_LED, (esp_timer_get_time() / 100000) & 1);
            vTaskDelay(pdMS_TO_TICKS(50));
        }
    }
    wifi_start();
    xTaskCreatePinnedToCore(stream_task, "stream", 6144, NULL, configMAX_PRIORITIES - 3, NULL, 1);
}
