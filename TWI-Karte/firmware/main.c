/* TWI Pi-Telex - firmware of the TWI-Karte, ATmega328P part.
 *
 * Runs on
 * - the serial interface of the i-Telex card "TW39 + Seriell" (TW39 "Plus"),
 *   from version 2.0 on (serial part at the bottom), crystal 6.144 MHz
 * - an Arduino Nano v3, 16 MHz, compiled with -DNANO, see
 *   doc/TWI-Karte_Nano.md. The pins are the same.
 *
 * License: GPL3
 */
#include <avr/interrupt.h>
#include <avr/io.h>
#include <avr/wdt.h>
#include <util/twi.h>

#include "core.h"

#ifndef F_CPU
#define F_CPU 6144000UL
#endif
#define BAUD 38400UL
#define BUS_HZ 30000UL

#define RED_PORT PORTB
#define RED_DDR  DDRB
#define RED_BIT  2
#define YEL_PORT PORTC
#define YEL_DDR  DDRC
#define YEL_BIT  1
#define GRN_PORT PORTC
#define GRN_DDR  DDRC
#define GRN_BIT  2
#define BLU_PORT PORTC
#define BLU_DDR  DDRC
#define BLU_BIT  3
#define KEY_PORT PORTC
#define KEY_PIN  PINC
#define KEY_BIT  0
#define RTS_PORT PORTD
#define RTS_DDR  DDRD
#define RTS_BIT  2

/* --- UART ------------------------------------------------------------ */

static volatile uint8_t rxb[64], txb[128];
static volatile uint8_t rx_w, rx_r, tx_w, tx_r;

ISR(USART_RX_vect)
{
    uint8_t c = UDR0;
    uint8_t n = (rx_w + 1) & 63;
    if (n != rx_r) {
        rxb[rx_w] = c;
        rx_w = n;
    }
}

ISR(USART_UDRE_vect)
{
    if (tx_r == tx_w) {
        UCSR0B &= ~_BV(UDRIE0);
    } else {
        UDR0 = txb[tx_r];
        tx_r = (tx_r + 1) & 127;
    }
}

void hal_uart_put(uint8_t c)
{
    uint8_t n = (tx_w + 1) & 127;
    if (n == tx_r) return;          /* full: checksum reveals the loss */
    txb[tx_w] = c;
    tx_w = n;
    cli();
    UCSR0B |= _BV(UDRIE0);
    sei();
}

/* --- TWI (i-Telex bus), multi master ----------------------------------- */

static volatile uint8_t op_result = BUS_OK, op_status;
static volatile bool op_pending;
static uint8_t op, op_addr, op_len;
static const uint8_t *op_data;
static volatile uint8_t op_pos;
static volatile bool op_write;
static bool listening;
static volatile uint16_t ticks;
static uint8_t op_start;

#define TWI_ON (_BV(TWEN) | _BV(TWIE) | _BV(TWEA))

/* status of the other card allows the packet */
static bool op_allowed(void)
{
    switch (op) {
    case OP_IF_FREE:      return op_status & 0x80;
    case OP_IF_BUSY:      return !(op_status & 0x80);
    case OP_IF_CONNECTED: return (op_status & 0xA0) == 0x20;
    }
    return false;
}

static void op_done(uint8_t result)
{
    op_result = result;
    op_pending = false;
}

ISR(TWI_vect)
{
    uint8_t cr = TWI_ON | _BV(TWINT);
    /* An operation interrupted by a packet from another card is started
     * (again) as soon as the bus is free. */
#define RETRY() do { if (op_pending) cr |= _BV(TWSTA); } while (0)

    switch (TW_STATUS) {
    /* master */
    case TW_START:
        op_pos = 0;
        op_write = op == OP_SEND || op == OP_BROADCAST;
        TWDR = (uint8_t)(op_addr << 1) | (op_write ? TW_WRITE : TW_READ);
        break;
    case TW_REP_START:
        op_write = true;
        TWDR = (uint8_t)(op_addr << 1) | TW_WRITE;
        break;
    case TW_MT_SLA_ACK:
        TWDR = op_data[op_pos++];
        break;
    case TW_MT_DATA_ACK:
        if (op_pos < op_len) {
            TWDR = op_data[op_pos++];
            break;
        }
        op_done(BUS_OK);
        cr |= _BV(TWSTO);
        break;
    case TW_MT_DATA_NACK:           /* normal: cards accept one byte only */
        op_done(BUS_OK);
        cr |= _BV(TWSTO);
        break;
    case TW_MT_SLA_NACK:
    case TW_MR_SLA_NACK:
        op_done(BUS_NO_ANSWER);
        cr |= _BV(TWSTO);
        break;
    case TW_MR_SLA_ACK:
        cr &= ~_BV(TWEA);           /* one byte only */
        break;
    case TW_MR_DATA_ACK:
    case TW_MR_DATA_NACK:
        op_status = TWDR;
        if (op_allowed()) {
            /* Repeated start: nobody can get in between */
            cr |= _BV(TWSTA);
            break;
        }
        op_done(op == OP_READ ? BUS_OK : BUS_REFUSED);
        cr |= _BV(TWSTO);
        break;
    case TW_MT_ARB_LOST:            /* same code for receive */
        RETRY();
        break;

    /* slave receiver */
    case TW_SR_ARB_LOST_SLA_ACK:
    case TW_SR_SLA_ACK:
        cr &= ~_BV(TWEA);           /* one byte only */
        break;
    case TW_SR_DATA_ACK:
    case TW_SR_DATA_NACK:
        core_bus_rx(TWDR);
        RETRY();
        break;
    case TW_SR_STOP:
        RETRY();
        break;

    /* slave transmitter */
    case TW_ST_ARB_LOST_SLA_ACK:
    case TW_ST_SLA_ACK:
    case TW_ST_DATA_ACK:
        TWDR = core_status();
        break;
    case TW_ST_DATA_NACK:
    case TW_ST_LAST_DATA:
        RETRY();
        break;

    case TW_BUS_ERROR:
    default:
        cr |= _BV(TWSTO);
        RETRY();
        break;
    }
    if (!listening) cr &= ~_BV(TWEA);
    TWCR = cr;
}

static void twi_init(void)
{
    TWCR = 0;
    TWSR = 1;                       /* prescaler 4 */
    TWBR = (F_CPU / BUS_HZ - 16) / (2 * 4);
    TWCR = listening ? TWI_ON : TWI_ON & ~_BV(TWEA);
}

void hal_bus_listen(uint8_t addr)
{
    cli();
    listening = addr != 0;
    TWAR = (uint8_t)(addr << 1);    /* general call not used */
    /* TWINT written as 0: leaves a pending event untouched */
    if (listening) TWCR = (TWCR & ~_BV(TWINT)) | _BV(TWEA);
    else TWCR = TWCR & ~(_BV(TWINT) | _BV(TWEA));
    sei();
}

void hal_bus_start(uint8_t o, uint8_t addr, const uint8_t *data, uint8_t len)
{
    cli();
    op = o;
    op_addr = addr;
    op_data = data;
    op_len = len;
    op_pending = true;
    op_result = BUS_BUSY;
    op_start = (uint8_t)ticks;
    TWCR = (TWCR & ~_BV(TWINT)) | _BV(TWSTA);
    sei();
}

uint8_t hal_bus_result(uint8_t *status)
{
    uint8_t r;
    cli();
    if (op_result == BUS_BUSY && (uint8_t)((uint8_t)ticks - op_start) > 200) {
        /* 50 ms without success: bus or TWI unit hangs */
        twi_init();
        op_done(BUS_NO_ANSWER);
    }
    r = op_result;
    *status = op_status;
    sei();
    return r;
}

/* --- rest ------------------------------------------------------------ */

#ifdef NANO
/* 16 MHz: 250 us don't fit into the 8 bit timer */
ISR(TIMER1_COMPA_vect) { ticks++; }

/* Some boot loaders of the Nano hang after a watchdog reset. So the watchdog
 * triggers an interrupt which restarts the firmware only. */
ISR(WDT_vect, ISR_NAKED)
{
    __asm__ __volatile__ ("jmp 0");
}
#else
ISR(TIMER0_COMPA_vect) { ticks++; }
#endif

void hal_lock(void) { cli(); }
void hal_unlock(void) { sei(); }

static void led(volatile uint8_t *port, uint8_t bit, uint8_t on)
{
    if (on) *port |= _BV(bit); else *port &= (uint8_t)~_BV(bit);
}

void hal_led(uint8_t m)
{
    led(&RED_PORT, RED_BIT, m & LED_RED);
    led(&YEL_PORT, YEL_BIT, m & LED_YELLOW);
    led(&GRN_PORT, GRN_BIT, m & LED_GREEN);
    led(&BLU_PORT, BLU_BIT, m & LED_BLUE);
}

int main(void)
{
    uint16_t done = 0, now;

    MCUSR = 0;
#ifdef NANO
    cli();                          /* see WDT_vect */
    wdt_reset();
    WDTCSR = _BV(WDCE) | _BV(WDE);
    WDTCSR = _BV(WDIE) | _BV(WDP2) | _BV(WDP1);     /* 1 s, no reset */

    /* pull-ups for all unused inputs; PB5: LED on the Nano, off */
    PORTB = 0x1B;
    DDRB |= _BV(5);
    PORTD = 0xF8;
#else
    wdt_enable(WDTO_1S);

    /* pull-ups for all unused inputs of port B; the SW-TWI lines of the
     * EEPROM (PB0, PD7) have external ones */
    PORTB = 0x3A;
#endif
    RED_DDR |= _BV(RED_BIT);
    YEL_DDR |= _BV(YEL_BIT);
    GRN_DDR |= _BV(GRN_BIT);
    BLU_DDR |= _BV(BLU_BIT);
    KEY_PORT |= _BV(KEY_BIT);
    RTS_DDR |= _BV(RTS_BIT);        /* low = ready */
    RTS_PORT &= (uint8_t)~_BV(RTS_BIT);

    PORTD |= _BV(0);                /* RxD must not float */
#ifdef NANO
    UBRR0 = 25;                     /* 38461 baud, +0.2 % */
#else
    UBRR0 = F_CPU / 16 / BAUD - 1;  /* 9, exact */
#endif
    UCSR0A = 0;
    UCSR0C = _BV(UCSZ01) | _BV(UCSZ00);
    UCSR0B = _BV(RXCIE0) | _BV(RXEN0) | _BV(TXEN0);

#ifdef NANO
    TCCR1A = 0;
    TCCR1B = _BV(WGM12) | _BV(CS11);    /* / 8 */
    OCR1A = F_CPU / 8 / (1000000UL / TICK_US) - 1;
    TIMSK1 = _BV(OCIE1A);
#else
    TCCR0A = _BV(WGM01);
    TCCR0B = _BV(CS01);             /* / 8 */
    OCR0A = F_CPU / 8 / (1000000UL / TICK_US) - 1;
    TIMSK0 = _BV(OCIE0A);
#endif

    twi_init();
    sei();
    core_init();

    for (;;) {
        wdt_reset();
        while (rx_r != rx_w) {
            uint8_t c = rxb[rx_r];
            rx_r = (rx_r + 1) & 63;
            core_host_byte(c);
        }
        cli();
        now = ticks;
        sei();
        if (done != now) {
            done++;
            core_tick();
            core_key(!(KEY_PIN & _BV(KEY_BIT)));
        }
        core_poll();
    }
}
