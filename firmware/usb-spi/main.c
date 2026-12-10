#include "hardware/spi.h"
#include "pico/stdlib.h"
#include "tusb.h"

#include "bridge_protocol.h"
#include "tmc9660_addon.h"

enum {
    uart_oe_pin = 2,
    miso_pin = 4,
    cs_pin = 5,
    sck_pin = 6,
    mosi_pin = 7,
    spi_hz = 1000000,
    cs_delay_us = 2,
};

static bridge_parser_t parser;
static bool usb_session_closed;
static const char info_reply[] = "OK RIPFIN_ONE_SPI/1 " RIPFIN_CHIP "\n";

static void init_pins(void) {
    // GP2 disables the separate UART translator. U14 SPI OE is hardwired.
    gpio_init(uart_oe_pin);
    gpio_put(uart_oe_pin, false);
    gpio_set_dir(uart_oe_pin, GPIO_OUT);

    gpio_init(cs_pin);
    gpio_put(cs_pin, true);
    gpio_set_dir(cs_pin, GPIO_OUT);

    spi_init(spi0, spi_hz);
    spi_set_format(spi0, 8, SPI_CPOL_1, SPI_CPHA_1, SPI_MSB_FIRST);
    gpio_set_function(miso_pin, GPIO_FUNC_SPI);
    gpio_set_function(sck_pin, GPIO_FUNC_SPI);
    gpio_set_function(mosi_pin, GPIO_FUNC_SPI);
}

static void spi_transfer(const uint8_t *tx, uint8_t *rx, size_t length) {
    gpio_put(cs_pin, false);
    busy_wait_us_32(cs_delay_us);
    spi_write_read_blocking(spi0, tx, rx, length);
    busy_wait_us_32(cs_delay_us);
    gpio_put(cs_pin, true);
    busy_wait_us_32(cs_delay_us);
}

static bool boot_exchange(const uint8_t tx[5], uint8_t rx[5]) {
    tud_task();
    if (usb_session_closed || !tud_cdc_connected()) {
        return false;
    }
    spi_transfer(tx, rx, 5);
    return true;
}

static void load_addon(void) {
    usb_session_closed = false;
    const tmc9660_addon_result_t result =
        tmc9660_load_addon(boot_exchange, busy_wait_us_32, &ripfin_addon);
    if (usb_session_closed || !tud_cdc_connected()) {
        return;
    }
    switch (result) {
    case ADDON_OK:
        tud_cdc_write_str("OK ADDON 9660 1.0.0\n");
        break;
    case ADDON_NO_BOOTLOADER:
        tud_cdc_write_str("ERR no TMC9660 bootloader\n");
        break;
    case ADDON_INCOMPATIBLE_SRAM:
        tud_cdc_write_str("ERR incompatible SRAM\n");
        break;
    case ADDON_UPLOAD_FAILED:
        tud_cdc_write_str("ERR addon upload\n");
        break;
    case ADDON_VERIFY_FAILED:
        tud_cdc_write_str("ERR addon verification\n");
        break;
    }
}

static void reply_with_transfer(const bridge_transfer_t *transfer) {
    static const char digits[] = "0123456789abcdef";
    uint8_t rx[BRIDGE_MAX_TRANSFER];
    char reply[4 + 2 * BRIDGE_MAX_TRANSFER] = "OK ";
    spi_transfer(transfer->bytes, rx, transfer->length);
    for (size_t i = 0; i < transfer->length; ++i) {
        reply[3 + 2 * i] = digits[rx[i] >> 4];
        reply[4 + 2 * i] = digits[rx[i] & 0x0f];
    }
    reply[3 + 2 * transfer->length] = '\n';
    tud_cdc_write(reply, 4 + 2 * transfer->length);
}

void tud_cdc_line_state_cb(uint8_t port, bool dtr, bool rts) {
    (void)port;
    (void)rts;
    if (!dtr) {
        usb_session_closed = true;
        parser = (bridge_parser_t){0};
        tud_cdc_read_flush();
        tud_cdc_write_clear();
    }
}

void tud_umount_cb(void) {
    usb_session_closed = true;
    parser = (bridge_parser_t){0};
}

int main(void) {
    init_pins();
    const tusb_rhport_init_t usb = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
    tusb_init(0, &usb);

    for (;;) {
        tud_task();
        if (!tud_cdc_connected() || tud_cdc_write_available() < sizeof(info_reply)) {
            continue;
        }
        const int byte = tud_cdc_read_char();
        if (byte < 0) {
            continue;
        }
        bridge_transfer_t transfer;
        switch (bridge_feed(&parser, (uint8_t)byte, &transfer)) {
        case BRIDGE_INFO:
            tud_cdc_write_str(info_reply);
            break;
        case BRIDGE_LOAD_ADDON:
            load_addon();
            break;
        case BRIDGE_TRANSFER:
            reply_with_transfer(&transfer);
            break;
        case BRIDGE_INVALID:
            tud_cdc_write_str("ERR command\n");
            break;
        case BRIDGE_PENDING:
            continue;
        }
        tud_cdc_write_flush();
    }
}
