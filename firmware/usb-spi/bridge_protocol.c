#include <string.h>

#include "bridge_protocol.h"

static int hex_digit(char character) {
    if (character >= '0' && character <= '9') {
        return character - '0';
    }
    if (character >= 'a' && character <= 'f') {
        return character - 'a' + 10;
    }
    if (character >= 'A' && character <= 'F') {
        return character - 'A' + 10;
    }
    return -1;
}

bridge_event_t bridge_feed(bridge_parser_t *parser, uint8_t byte, bridge_transfer_t *transfer) {
    if (byte != '\n') {
        if (parser->length == sizeof(parser->line)) {
            parser->overflow = true;
        } else {
            parser->line[parser->length++] = (char)byte;
        }
        return BRIDGE_PENDING;
    }

    size_t length = parser->length;
    bool overflow = parser->overflow;
    parser->length = 0;
    parser->overflow = false;
    if (overflow) {
        return BRIDGE_INVALID;
    }
    if (length && parser->line[length - 1] == '\r') {
        --length;
    }
    if (length == 0) {
        return BRIDGE_PENDING;
    }
    if (length == 4 && memcmp(parser->line, "INFO", length) == 0) {
        return BRIDGE_INFO;
    }
    if (length == 10 && memcmp(parser->line, "LOAD-ADDON", length) == 0) {
        return BRIDGE_LOAD_ADDON;
    }

    static const char prefix[] = "XFER ";
    const size_t prefix_length = sizeof(prefix) - 1;
    if (length <= prefix_length || memcmp(parser->line, prefix, prefix_length) != 0) {
        return BRIDGE_INVALID;
    }
    const size_t digits = length - prefix_length;
    if (digits % 2 || digits > 2 * BRIDGE_MAX_TRANSFER) {
        return BRIDGE_INVALID;
    }
    for (size_t i = 0; i < digits; i += 2) {
        const int high = hex_digit(parser->line[prefix_length + i]);
        const int low = hex_digit(parser->line[prefix_length + i + 1]);
        if (high < 0 || low < 0) {
            return BRIDGE_INVALID;
        }
        transfer->bytes[i / 2] = (uint8_t)((high << 4) | low);
    }
    transfer->length = digits / 2;
    return BRIDGE_TRANSFER;
}
