/* TWI Pi-Telex - firmware of the TWI-Karte
 *
 * Hardware independent part: i-Telex bus state machine, 5 bit code
 * serialiser / deserialiser and the serial link to piTelex.
 *
 * Bus protocol: i-Telex "TWICommSpecification", serial link: see
 * doc/txDevTWI.md.
 *
 * License: GPL3
 */
#ifndef CORE_H
#define CORE_H

#include <stdbool.h>
#include <stdint.h>

#define FW_VERSION "2"

#define TICK_US 250u    /* period of core_tick() */

/* bus operations; OP_IF_... read the status of the other card first and send
 * only if it is as required, otherwise the result is BUS_REFUSED */
enum { OP_READ, OP_SEND, OP_BROADCAST, OP_IF_FREE, OP_IF_BUSY, OP_IF_CONNECTED };
/* results of bus operations */
enum { BUS_BUSY, BUS_OK, BUS_NO_ANSWER, BUS_REFUSED };

/* LEDs */
#define LED_RED    1u   /* no valid connection to piTelex */
#define LED_YELLOW 2u   /* dialling / call being set up */
#define LED_GREEN  4u   /* connection established */
#define LED_BLUE   8u   /* space level on the line */

/* --- implemented by core.c ------------------------------------------- */
void core_init(void);
void core_tick(void);               /* every TICK_US, main context */
void core_poll(void);               /* as often as possible, main context */
void core_host_byte(uint8_t c);     /* byte from piTelex, main context */
void core_button(void);
void core_bus_rx(uint8_t b);        /* byte from bus, interrupt context */
uint8_t core_status(void);          /* status byte for bus, interrupt context */

/* --- implemented by main.c (or by the test bench) --------------------- */
/* Start a bus operation; only called if none is running. The data buffer
 * stays valid until hal_bus_result() has returned something else than
 * BUS_BUSY. */
void hal_bus_start(uint8_t op, uint8_t addr, const uint8_t *data, uint8_t len);
uint8_t hal_bus_result(uint8_t *status);
void hal_bus_listen(uint8_t addr);  /* 0: do not react to any address */
void hal_uart_put(uint8_t c);
void hal_led(uint8_t mask);
void hal_lock(void);                /* interrupts off / on */
void hal_unlock(void);

#endif
