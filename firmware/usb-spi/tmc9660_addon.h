#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    const uint8_t *data;
    size_t length;
    uint32_t address;
    uint32_t crc;
} tmc9660_addon_t;

extern const tmc9660_addon_t ripfin_addon;

typedef enum {
    ADDON_OK,
    ADDON_NO_BOOTLOADER,
    ADDON_INCOMPATIBLE_SRAM,
    ADDON_UPLOAD_FAILED,
    ADDON_VERIFY_FAILED,
} tmc9660_addon_result_t;

typedef bool (*tmc9660_exchange_t)(const uint8_t tx[5], uint8_t rx[5]);
typedef void (*tmc9660_delay_t)(uint32_t microseconds);

tmc9660_addon_result_t tmc9660_load_addon(tmc9660_exchange_t exchange, tmc9660_delay_t delay,
                                        const tmc9660_addon_t *addon);
