#include "hardware/regs/uart.h"
#include "hardware/uart.h"
#include "pico/stdlib.h"
#include "tusb.h"

enum { tx_pin = 0, rx_pin = 1, translate_enable = 2, default_baud = 115200 };

static uint32_t next_baud;
static bool sending_break;
static bool break_until_disconnected;
static absolute_time_t break_deadline;

void tud_cdc_line_coding_cb(uint8_t port, cdc_line_coding_t const *coding) {
    (void)port;
    if (coding->data_bits == 8 && coding->parity == 0 && coding->stop_bits == 0 && coding->bit_rate) {
        next_baud = coding->bit_rate;
    }
}

void tud_cdc_send_break_cb(uint8_t port, uint16_t duration) {
    (void)port;
    sending_break = duration != 0;
    break_until_disconnected = duration == UINT16_MAX;
    break_deadline = make_timeout_time_ms(duration);
    uart_set_break(uart0, sending_break);
}

void tud_cdc_line_state_cb(uint8_t port, bool dtr, bool rts) {
    (void)port;
    (void)rts;
    if (!dtr && sending_break) {
        sending_break = false;
        uart_set_break(uart0, false);
    }
}

int main(void) {
    gpio_init(translate_enable);
    gpio_put(translate_enable, false);
    gpio_set_dir(translate_enable, GPIO_OUT);
    uart_init(uart0, default_baud);
    uart_set_format(uart0, 8, 1, UART_PARITY_NONE);
    gpio_set_function(tx_pin, GPIO_FUNC_UART);
    gpio_set_function(rx_pin, GPIO_FUNC_UART);
    tusb_init();
    gpio_put(translate_enable, true);

    for (;;) {
        tud_task();
        if (sending_break && (!tud_mounted() ||
            (!break_until_disconnected && time_reached(break_deadline)))) {
            sending_break = false;
            uart_set_break(uart0, false);
        }
        if (next_baud && !sending_break && (uart_get_hw(uart0)->fr & UART_UARTFR_BUSY_BITS) == 0) {
            uart_set_baudrate(uart0, next_baud);
            next_baud = 0;
        }
        while (!sending_break && !next_baud && uart_is_writable(uart0) && tud_cdc_available()) {
            uart_putc_raw(uart0, (char)tud_cdc_read_char());
        }
        if (tud_mounted()) {
            while (uart_is_readable(uart0) && tud_cdc_write_available()) {
                tud_cdc_write_char(uart_getc(uart0));
            }
            tud_cdc_write_flush();
        } else {
            while (uart_is_readable(uart0)) {
                (void)uart_getc(uart0);
            }
        }
    }
}
