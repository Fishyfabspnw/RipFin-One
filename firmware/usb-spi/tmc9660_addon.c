#include "tmc9660_addon.h"

enum {
    get_info = 0,
    set_bank = 9,
    set_address = 11,
    read_32 = 12,
    read_32_inc = 13,
    write_32 = 18,
    write_32_inc = 19,
    write_checksum = 26,
    start_app = 27,
    no_op = 29,
    sram_bank = 0,
    chip_type = 0,
    sram_start = 5,
    sram_size = 6,
    boot_delay_us = 100,
    startup_delay_us = 25000,
};

static bool boot_command(tmc9660_exchange_t exchange, tmc9660_delay_t delay,
                         uint8_t command, uint32_t value, uint32_t wait_us, uint32_t *reply) {
    uint8_t rx[5];
    const uint8_t request[] = {
        command, (uint8_t)(value >> 24), (uint8_t)(value >> 16), (uint8_t)(value >> 8), (uint8_t)value,
    };
    if (!exchange(request, rx)) {
        return false;
    }
    delay(wait_us);
    if (command == start_app) {
        // The addon returns control to the bootloader. Verify its metadata afterward.
        return true;
    }

    const uint8_t nop[5] = {no_op};
    if (!exchange(nop, rx)) {
        return false;
    }
    delay(boot_delay_us);
    if (rx[0] != 0) {
        return false;
    }
    if (reply) {
        *reply = ((uint32_t)rx[1] << 24) | ((uint32_t)rx[2] << 16) |
                 ((uint32_t)rx[3] << 8) | rx[4];
    }
    return true;
}

static bool check_installed(tmc9660_exchange_t exchange, tmc9660_delay_t delay, bool *installed) {
    uint32_t key;
    *installed = false;
    if (!boot_command(exchange, delay, set_bank, sram_bank, boot_delay_us, NULL) ||
        !boot_command(exchange, delay, set_address, 0x20c00, boot_delay_us, NULL) ||
        !boot_command(exchange, delay, read_32, 0, boot_delay_us, &key)) {
        return false;
    }
    if (key != 0x6b657921) {
        return true;
    }
    uint32_t id, version;
    if (!boot_command(exchange, delay, set_address, 0x2bff8, boot_delay_us, NULL) ||
        !boot_command(exchange, delay, read_32_inc, 0, boot_delay_us, &id) ||
        !boot_command(exchange, delay, read_32, 0, boot_delay_us, &version)) {
        return false;
    }
    *installed = id == 0x30363639 && version == 0x00010000;
    return true;
}

tmc9660_addon_result_t tmc9660_load_addon(tmc9660_exchange_t exchange, tmc9660_delay_t delay,
                                        const tmc9660_addon_t *addon) {
    uint32_t value;
    if (!boot_command(exchange, delay, get_info, chip_type, boot_delay_us, &value) ||
        value != 0x544d0001) {
        return ADDON_NO_BOOTLOADER;
    }
    if (!boot_command(exchange, delay, get_info, sram_start, boot_delay_us, &value) ||
        value != addon->address ||
        !boot_command(exchange, delay, get_info, sram_size, boot_delay_us, &value) ||
        value < addon->length) {
        return ADDON_INCOMPATIBLE_SRAM;
    }

    bool installed;
    if (!check_installed(exchange, delay, &installed)) {
        return ADDON_VERIFY_FAILED;
    }
    if (installed) {
        return ADDON_OK;
    }

    // The first eight bytes hold the final length and checksum.
    if (!boot_command(exchange, delay, set_address, addon->address + 8, boot_delay_us, NULL)) {
        return ADDON_UPLOAD_FAILED;
    }
    for (size_t i = 8; i < addon->length; i += 4) {
        const uint8_t *word = addon->data + i;
        value = word[0] | ((uint32_t)word[1] << 8) |
                ((uint32_t)word[2] << 16) | ((uint32_t)word[3] << 24);
        if (!boot_command(exchange, delay, write_32_inc, value, boot_delay_us, NULL)) {
            return ADDON_UPLOAD_FAILED;
        }
    }

    const uint32_t checksum_delay_us = boot_delay_us + (uint32_t)(addon->length / 8) * 3;
    if (!boot_command(exchange, delay, set_address, addon->address, boot_delay_us, NULL) ||
        !boot_command(exchange, delay, write_32, (uint32_t)addon->length, boot_delay_us, NULL) ||
        !boot_command(exchange, delay, write_checksum, addon->crc, checksum_delay_us, &value) ||
        value != addon->crc ||
        !boot_command(exchange, delay, start_app, 0, startup_delay_us, NULL)) {
        return ADDON_UPLOAD_FAILED;
    }
    if (!check_installed(exchange, delay, &installed) || !installed) {
        return ADDON_VERIFY_FAILED;
    }
    return ADDON_OK;
}
