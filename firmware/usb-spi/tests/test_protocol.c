#include <assert.h>
#include <string.h>

#include "bridge_protocol.h"

static bridge_event_t feed_line(bridge_parser_t *parser, const char *line,
                                bridge_transfer_t *transfer) {
    bridge_event_t event = BRIDGE_PENDING;
    while (*line) {
        assert(event == BRIDGE_PENDING);
        event = bridge_feed(parser, (uint8_t)*line++, transfer);
    }
    return event;
}

int main(void) {
    bridge_parser_t parser = {0};
    bridge_transfer_t transfer;
    const uint8_t parameter_frame[] = {0x9d, 0x00, 0x10, 0, 0, 0, 0, 0xad};

    assert(feed_line(&parser, "INFO\n", &transfer) == BRIDGE_INFO);
    assert(feed_line(&parser, "LOAD-ADDON\r\n", &transfer) == BRIDGE_LOAD_ADDON);
    assert(feed_line(&parser, "XFER 9d0010", &transfer) == BRIDGE_PENDING);
    assert(feed_line(&parser, "00000000AD\r\n", &transfer) == BRIDGE_TRANSFER);
    assert(transfer.length == sizeof(parameter_frame));
    assert(memcmp(transfer.bytes, parameter_frame, sizeof(parameter_frame)) == 0);

    assert(feed_line(&parser, "XFER FF\n", &transfer) == BRIDGE_TRANSFER);
    assert(transfer.length == 1 && transfer.bytes[0] == 0xff);
    assert(feed_line(&parser, "XFER \n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 0\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 01ZZ\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 01\r02\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 010203040506070809\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 01", &transfer) == BRIDGE_PENDING);
    assert(bridge_feed(&parser, 0, &transfer) == BRIDGE_PENDING);
    assert(feed_line(&parser, "02\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "XFER 0102\n", &transfer) == BRIDGE_TRANSFER);
    assert(transfer.length == 2);

    assert(feed_line(&parser, "XFER 0102", &transfer) == BRIDGE_PENDING);
    parser = (bridge_parser_t){0};
    assert(feed_line(&parser, "03\n", &transfer) == BRIDGE_INVALID);
    assert(feed_line(&parser, "\r\n", &transfer) == BRIDGE_PENDING);
    assert(feed_line(&parser, "INFO\r\n", &transfer) == BRIDGE_INFO);
}
