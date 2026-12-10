#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "tmc9660_addon.h"

static const uint8_t image_data[48] = {[8] = 0x23, [9] = 0x45, [10] = 3};
static const tmc9660_addon_t image = {
    .data = image_data, .length = sizeof(image_data), .address = 0x2b3c0, .crc = 0xc0ffee00,
};

typedef struct {
    uint8_t command;
    uint32_t value;
    uint32_t reply;
} command_t;

static const command_t upload[] = {
    {0, 0, 0x544d0001}, {0, 5, 0x2b3c0}, {0, 6, 3072}, {9, 0, 0},
    {11, 0x20c00, 0}, {12, 0, 0},
    {11, 0x2b3c8, 0}, {19, 0x00034523, 0},
    {19, 0, 0}, {19, 0, 0}, {19, 0, 0}, {19, 0, 0}, {19, 0, 0},
    {19, 0, 0}, {19, 0, 0}, {19, 0, 0}, {19, 0, 0},
    {11, 0x2b3c0, 0}, {18, 48, 0}, {26, 0xc0ffee00, 0xc0ffee00},
    {27, 0, 0}, {9, 0, 0}, {11, 0x20c00, 0}, {12, 0, 0x6b657921},
    {11, 0x2bff8, 0}, {13, 0, 0x30363639}, {12, 0, 0x00010000},
};

static unsigned index;
static bool reply_pending;
static bool no_chip;
static bool bad_crc;

static bool exchange(const uint8_t tx[5], uint8_t rx[5]) {
    assert(index < sizeof(upload) / sizeof(upload[0]));
    memset(rx, 0, 5);
    const command_t *step = &upload[index];
    uint32_t value = ((uint32_t)tx[1] << 24) | ((uint32_t)tx[2] << 16) |
                     ((uint32_t)tx[3] << 8) | tx[4];
    if (!reply_pending) {
        assert(tx[0] == step->command && value == step->value);
        if (tx[0] == 27) {
            ++index;
        } else {
            reply_pending = true;
        }
        return true;
    }
    assert(tx[0] == 29 && value == 0);
    uint32_t reply = step->reply;
    if (no_chip || (bad_crc && step->command == 26)) {
        reply = 0;
    }
    rx[1] = (uint8_t)(reply >> 24);
    rx[2] = (uint8_t)(reply >> 16);
    rx[3] = (uint8_t)(reply >> 8);
    rx[4] = (uint8_t)reply;
    reply_pending = false;
    ++index;
    return true;
}

static void delay(uint32_t microseconds) {
    assert(microseconds >= 100);
}

int main(void) {
    assert(tmc9660_load_addon(exchange, delay, &image) == ADDON_OK);
    assert(index == sizeof(upload) / sizeof(upload[0]));

    index = 0;
    no_chip = true;
    assert(tmc9660_load_addon(exchange, delay, &image) == ADDON_NO_BOOTLOADER);
    assert(index == 1);

    index = 0;
    no_chip = false;
    bad_crc = true;
    assert(tmc9660_load_addon(exchange, delay, &image) == ADDON_UPLOAD_FAILED);
    assert(upload[index].command == 27);
}
