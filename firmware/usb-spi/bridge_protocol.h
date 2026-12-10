#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { BRIDGE_MAX_TRANSFER = 8 };

typedef enum {
    BRIDGE_PENDING,
    BRIDGE_INFO,
    BRIDGE_LOAD_ADDON,
    BRIDGE_TRANSFER,
    BRIDGE_INVALID,
} bridge_event_t;

typedef struct {
    char line[sizeof("XFER ") - 1 + 2 * BRIDGE_MAX_TRANSFER + 1];
    size_t length;
    bool overflow;
} bridge_parser_t;

typedef struct {
    uint8_t bytes[BRIDGE_MAX_TRANSFER];
    size_t length;
} bridge_transfer_t;

bridge_event_t bridge_feed(bridge_parser_t *parser, uint8_t byte, bridge_transfer_t *transfer);
