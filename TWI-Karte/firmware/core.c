/* TWI Pi-Telex - firmware of the TWI-Karte, hardware independent part.
 * See core.h. License: GPL3
 */
#include "core.h"

/* bus commands (i-Telex TWICommSpecification, table 3) */
#define CMD_ACTIVATE     0xA3
#define CMD_ACTIVATE_ACK 0xA5
#define CMD_DIAL_ACK     0xA6
#define CMD_HEARTBEAT    0xA9
#define CMD_DISCONN      0xAA
#define CMD_DISCONN_ACK  0xAC
#define CMD_DIGIT0       0xB0
#define CMD_DIGIT9       0xB9
#define CMD_SPACE        0x93
#define CMD_SPACE_REP    0x96
#define CMD_MARK         0x9C
#define CMD_MARK_REP     0x9A

#define ADDR_MIN 1
#define ADDR_MAX 110

/* status bits (table 2) */
#define ST_FREE      0x80
#define ST_EXCHANGE  0x20   /* if free */
#define ST_CONNECTED 0x20   /* if not free */
#define ST_ANSWER    0x10
#define ST_OUT_ON    0x08
#define ST_OUT_MARK  0x04
#define ST_IN_ON     0x02
#define ST_IN_MARK   0x01

#define MS(x) ((uint16_t)((x) * (1000u / TICK_US)))

#define T_HEARTBEAT  MS(500)
#define T_REPEAT     MS(2)
#define T_BUS_LOST   MS(4000)
#define T_DISCONNECT MS(3000)
#define T_CROSSING   MS(50)
#define T_HOST_LOST  MS(5000)
#define T_BUFFER     MS(400)
#define T_LAMP       MS(250)
#define T_KEY        MS(20)     /* debounce */
#define T_KEY_LONG   MS(800)    /* as on the Ethernet card */
#define T_BLINK      MS(1400)
#define T_BLINK_ON   MS(200)

typedef enum {
    S_OFF,          /* not available for others */
    S_FREE,
    S_RESERVED,     /* extension has connected to us */
    S_DIALLING,     /* extension may send digits */
    S_WAIT_ACK,     /* new handshake: waiting for printer of the caller */
    S_CALLING,      /* we are calling an extension */
    S_CONNECTED,
    S_DISCONNECT    /* waiting for acknowledge of our disconnect */
} state_t;

static state_t state;
static bool enabled, configured, new_handshake, host_ok;
static bool duplicate;              /* our number is used by another card */
static bool called_out;             /* we have called the extension */
static uint8_t own_addr, partner;
static uint16_t hold_ms;

/* shared with interrupt context */
static volatile uint8_t status;
static volatile bool rx_mark;
static volatile bool bus_alive;
#define RXQ 16u
static volatile uint8_t rxq[RXQ];
static volatile uint8_t rxq_w, rxq_r;

/* pending bus commands */
#define CMDQ 8u
static struct { uint8_t addr, cmd, op; } cmdq[CMDQ];
static uint8_t cmdq_w, cmdq_r;

/* running bus operation */
static enum { J_NONE, J_CMD, J_CHECK, J_CONNECT, J_QUERY, J_TIME } job;
static uint8_t job_buf[9];
static uint8_t job_addr, job_op;
static bool want_check, want_connect, want_time;
static bool cancel_connect;         /* hang up as soon as Connect is through */
static bool disconn_open;           /* partner seems to hang up itself */
static uint8_t retries;
static uint8_t want_query;
static uint8_t time_buf[9];

/* timers, count up in ticks and saturate */
static uint16_t t_bus, t_host, t_sent, t_state, t_buffer, t_on;
static uint16_t blink;
static uint32_t hold_ticks;

/* serialiser */
#define TXQ 64u
static uint8_t txq[TXQ];
static uint8_t txq_w, txq_r;
static uint16_t bit_us = 20000;
static uint16_t tx_acc, tx_len;
static uint8_t tx_bits, tx_n;       /* tx_n: 0 idle, 1 start, 2..6 data, 7 stop */
static bool tx_mark, sent_mark, sent_repeat;

/* deserialiser */
static uint16_t rx_acc, rx_wait;
static uint8_t rx_bits, rx_n;       /* 0 idle, 1..5 data, 6 stop, 7 wait mark */

/* line from host */
#define LINE 48u
static char line[LINE];
static uint8_t line_len;
static bool line_bad;

/* ------------------------------------------------------------------ */
/* messages to piTelex: <payload>*<xor checksum>\n */

static uint8_t msg_sum;

static void put(char c)
{
    msg_sum ^= (uint8_t)c;
    hal_uart_put((uint8_t)c);
}

static void put_hex(uint8_t v)
{
    static const char digits[] = "0123456789ABCDEF";
    put(digits[v >> 4]);
    put(digits[v & 15]);
}

static void put_dec(uint8_t v)
{
    if (v >= 100) put((char)('0' + v / 100));
    if (v >= 10) put((char)('0' + v / 10 % 10));
    put((char)('0' + v % 10));
}

static void msg_end(void)
{
    uint8_t s = msg_sum;
    put('*');
    put_hex(s);
    put('\n');
    msg_sum = 0;
}

static void msg(char c) { put(c); msg_end(); }
static void msg_n(char c, uint8_t n) { put(c); put_dec(n); msg_end(); }
static void msg_nn(char c, uint8_t a, uint8_t b)
{
    put(c); put_dec(a); put(','); put_dec(b); msg_end();
}

/* ------------------------------------------------------------------ */

static void set_status(void)
{
    uint8_t s;
    switch (state) {
    case S_FREE:     s = ST_FREE | ST_EXCHANGE; break;
    case S_RESERVED:
    case S_DIALLING:
    case S_WAIT_ACK: s = ST_ANSWER; break;
    case S_CONNECTED:
        s = ST_CONNECTED | ST_OUT_ON | ST_IN_ON;
        if (tx_mark) s |= ST_OUT_MARK;
        if (rx_mark) s |= ST_IN_MARK;
        break;
    default:         s = 0; break;
    }
    hal_lock();
    /* A Connect which has arrived meanwhile has cleared the free bit; it
     * must stay cleared until the Connect has been processed. */
    if (!((s & ST_FREE) && rxq_r != rxq_w))
        status = s;
    hal_unlock();
}

static bool in_call(void) { return state >= S_RESERVED; }

/* Same meaning as on the original terminal cards (TW39, ED1000):
 * yellow - extension is calling, green - extension is being called; the other
 * one of the two flickers when the extension types, blue when it prints.
 * red + green: printer is starting; blue: locked; red blinks: number in use.
 * Only steady red is our own: no connection to piTelex. */
static void show_leds(void)
{
    uint8_t m = 0;
    if (t_on < 4 * T_LAMP) {                /* lamp test */
        hal_led((uint8_t)(1u << (t_on / T_LAMP)));
        return;
    }
    if (!host_ok || !configured) {
        if (!(host_ok && duplicate) || blink < T_BLINK_ON) m |= LED_RED;
    } else if (state == S_OFF) {
        m |= LED_BLUE;
    }
    if (in_call()) {
        m |= called_out ? LED_GREEN : LED_YELLOW;
        if (state == S_CALLING) m |= LED_RED;
        if (state == S_CONNECTED) {
            if (!rx_mark) m |= called_out ? LED_YELLOW : LED_GREEN;
            if (!tx_mark) m |= LED_BLUE;
        }
    }
    hal_led(m);
}

static void go(state_t s)
{
    state = s;
    t_state = 0;
    if (s == S_CONNECTED) {
        rx_n = tx_n = 0;
        tx_mark = sent_mark = sent_repeat = true;
        hal_lock();
        rx_mark = true;
        hal_unlock();
    }
    set_status();
}

static void go_idle(void)
{
    partner = 0;
    want_connect = false;
    txq_r = txq_w;
    go(enabled && configured && host_ok ? S_FREE : S_OFF);
}

/* A free terminal card is blocked by packets which control a connection. If
 * the partner may have left meanwhile (e.g. restart of the card), its status
 * has to be checked first, see doc/iTelex_TWI_Bus.md. */
static void send_if(uint8_t op, uint8_t addr, uint8_t cmd)
{
    uint8_t n = (uint8_t)((cmdq_w + 1u) % CMDQ);
    if (n == cmdq_r) return;    /* only possible if bus is dead */
    cmdq[cmdq_w].addr = addr;
    cmdq[cmdq_w].cmd = cmd;
    cmdq[cmdq_w].op = op;
    cmdq_w = n;
}

static void send_to(uint8_t addr, uint8_t cmd) { send_if(OP_SEND, addr, cmd); }

static void disconnect(void)
{
    if (state == S_CALLING && want_connect) {   /* not yet on the bus */
        go_idle();
        msg_n('x', 0);
        return;
    }
    if (!in_call() || state == S_DISCONNECT) return;
    if (job == J_CONNECT) {
        /* Outcome unknown. If the extension is busy, it must not get our
         * disconnect: this would cut its current connection. */
        cancel_connect = true;
        return;
    }
    /* A terminal card hangs if both sides disconnect at the same moment. It
     * clears "connected" just before its own Disconnect. */
    send_if(state == S_CONNECTED ? OP_IF_CONNECTED : OP_IF_BUSY, partner, CMD_DISCONN);
    disconn_open = false;
    txq_r = txq_w;
    go(S_DISCONNECT);
}

/* end of connection; reason: 0 local, 1 remote, 2 timeout */
static void ended(uint8_t reason)
{
    go_idle();
    msg_n('x', reason);
}

/* ------------------------------------------------------------------ */
/* bus, interrupt context */

void core_bus_rx(uint8_t b)
{
    uint8_t n;
    bus_alive = true;
    switch (b) {
    case CMD_HEARTBEAT:
        return;
    case CMD_MARK: case CMD_MARK_REP:
        rx_mark = true;
        return;
    case CMD_SPACE: case CMD_SPACE_REP:
        rx_mark = false;
        return;
    }
    if (b >= ADDR_MIN && b <= ADDR_MAX)
        status &= (uint8_t)~(ST_FREE | ST_EXCHANGE);
    n = (uint8_t)((rxq_w + 1u) % RXQ);
    if (n != rxq_r) {
        rxq[rxq_w] = b;
        rxq_w = n;
    }
}

uint8_t core_status(void) { return status; }

/* ------------------------------------------------------------------ */

static void bus_command(uint8_t b)
{
    if (b >= ADDR_MIN && b <= ADDR_MAX) {
        if (state == S_FREE) {
            partner = b;
            called_out = false;
            t_bus = 0;
            go(S_RESERVED);
            msg_n('i', b);
        } else if (b != partner) {
            send_to(b, CMD_DISCONN);    /* lost race: turn caller away */
        }
        return;
    }
    if (b >= CMD_DIGIT0 && b <= CMD_DIGIT9) {
        if (state == S_DIALLING) msg_n('w', b - CMD_DIGIT0);
        return;
    }
    switch (b) {
    case CMD_ACTIVATE:
        if (state == S_RESERVED) {
            send_to(partner, CMD_DIAL_ACK);
            go(S_DIALLING);
            msg('a');
        }
        break;
    case CMD_ACTIVATE_ACK:
        if ((state == S_CALLING && !want_connect) || state == S_WAIT_ACK) {
            hold_ticks = 0;
            go(S_CONNECTED);
            msg('o');
        }
        break;
    case CMD_DISCONN:
        if (in_call()) {
            send_to(partner, CMD_DISCONN_ACK);
            ended(state == S_DISCONNECT ? 0 : 1);
        }
        break;
    case CMD_DISCONN_ACK:
        if (state == S_DISCONNECT) ended(0);
        break;
    }
}

static void job_done(uint8_t result, uint8_t st)
{
    switch (job) {
    case J_CHECK:
        configured = result == BUS_NO_ANSWER;
        duplicate = !configured;
        hal_bus_listen(configured ? own_addr : 0);
        msg_nn('c', own_addr, configured ? 0 : 1);
        go_idle();
        break;
    case J_CONNECT:
        if (cancel_connect || state != S_CALLING) {
            cancel_connect = false;
            if (result == BUS_OK) {
                send_to(job_addr, CMD_DISCONN);
                if (state == S_CALLING) go(S_DISCONNECT);
            } else if (state == S_CALLING) {
                ended(0);
            }
            break;
        }
        msg_nn('k', job_addr, result == BUS_OK ? 0 : result == BUS_REFUSED ? 1 : 2);
        if (result == BUS_OK) {
            send_to(partner, CMD_ACTIVATE);
            t_bus = 0;
        } else {
            go_idle();
        }
        break;
    case J_QUERY:
        put('s'); put_dec(job_addr); put(',');
        if (result == BUS_OK) put_hex(st); else put('-');
        msg_end();
        break;
    case J_CMD:
        if (result == BUS_NO_ANSWER && in_call() && job_addr == partner) {
            if (job_buf[0] == CMD_MARK || job_buf[0] == CMD_SPACE
                || job_buf[0] == CMD_MARK_REP || job_buf[0] == CMD_SPACE_REP) {
                sent_repeat = false;        /* send level again soon */
            } else if (job_buf[0] != CMD_HEARTBEAT && retries < 3) {
                retries++;
                send_if(job_op, job_addr, job_buf[0]);
                break;
            }
        }
        retries = 0;
        if (!in_call() || job_addr != partner) break;
        if (result == BUS_REFUSED && !(st & ST_FREE)) {
            disconn_open = true;            /* wait for its Disconnect */
        } else if (result == BUS_REFUSED
                   || (result == BUS_NO_ANSWER && state == S_DISCONNECT)) {
            /* The card has left the connection, e.g. restarted. */
            ended(state == S_DISCONNECT ? 0 : 2);
        }
        break;
    default:
        break;
    }
    job = J_NONE;
}

static void start_job(void)
{
    if (cmdq_r != cmdq_w) {
        job = J_CMD;
        job_buf[0] = cmdq[cmdq_r].cmd;
        job_addr = cmdq[cmdq_r].addr;
        job_op = cmdq[cmdq_r].op;
        cmdq_r = (uint8_t)((cmdq_r + 1u) % CMDQ);
        t_sent = 0;
        hal_bus_start(job_op, job_addr, job_buf, 1);
        return;
    }
    if (state == S_CONNECTED && tx_mark != sent_mark) {
        job_buf[0] = tx_mark ? CMD_MARK : CMD_SPACE;
        sent_mark = tx_mark;
        sent_repeat = false;
    } else if (state == S_CONNECTED && !sent_repeat && t_sent >= T_REPEAT) {
        job_buf[0] = sent_mark ? CMD_MARK_REP : CMD_SPACE_REP;
        sent_repeat = true;
    } else if (in_call() && !want_connect && t_sent >= T_HEARTBEAT) {
        job_buf[0] = state != S_CONNECTED ? CMD_HEARTBEAT
                   : sent_mark ? CMD_MARK_REP : CMD_SPACE_REP;
    } else {
        if (want_check) {
            want_check = false;
            job = J_CHECK;
            job_addr = own_addr;
            hal_bus_start(OP_READ, own_addr, job_buf, 0);
        } else if (want_connect) {
            want_connect = false;
            job = J_CONNECT;
            job_addr = partner;
            job_buf[0] = own_addr;
            t_sent = 0;
            hal_bus_start(OP_IF_FREE, partner, job_buf, 1);
        } else if (want_query) {
            job = J_QUERY;
            job_addr = want_query;
            want_query = 0;
            hal_bus_start(OP_READ, job_addr, job_buf, 0);
        } else if (want_time) {
            want_time = false;
            job = J_TIME;
            hal_bus_start(OP_BROADCAST, 0, time_buf, sizeof time_buf);
        }
        return;
    }
    job = J_CMD;
    t_sent = 0;
    hal_bus_start(OP_SEND, partner, job_buf, 1);
}

/* ------------------------------------------------------------------ */
/* commands from piTelex */

static const char *arg_p;

static uint16_t arg(void)       /* next decimal argument, 0 if missing */
{
    uint16_t v = 0;
    while (*arg_p >= '0' && *arg_p <= '9')
        v = (uint16_t)(v * 10u + (uint8_t)(*arg_p++ - '0'));
    if (*arg_p == ',') arg_p++;
    return v;
}

static int8_t hex(char c)
{
    if (c >= '0' && c <= '9') return (int8_t)(c - '0');
    if (c >= 'A' && c <= 'F') return (int8_t)(c - 'A' + 10);
    return -1;
}

static uint8_t tx_count(void) { return (uint8_t)((txq_w - txq_r) % TXQ); }

static void host_command(void)
{
    uint8_t a, i;
    uint16_t v;
    arg_p = line + 1;

    if (!host_ok) {
        host_ok = true;
        if (line[0] != 'C') msg('r');       /* ask for configuration */
    }
    t_host = 0;

    switch (line[0]) {
    case 'H':
        break;
    case 'V':
        put('v'); put(FW_VERSION[0]); msg_end();
        break;
    case 'C':                               /* address, hold time, handshake */
        a = (uint8_t)arg();
        hold_ms = arg();
        new_handshake = arg() != 0;
        if (in_call()) disconnect();
        enabled = false;
        configured = false;
        if (a < ADDR_MIN || a > ADDR_MAX) break;
        own_addr = a;
        hal_bus_listen(0);
        go_idle();
        want_check = true;
        break;
    case 'E':
        enabled = arg() != 0;
        if (!in_call()) go_idle();
        break;
    case 'B':                               /* bit length in us */
        v = arg();
        if (v >= 4000 && v <= 40000) bit_us = v;
        break;
    case 'K':                               /* call extension */
        a = (uint8_t)arg();
        if ((state == S_FREE || state == S_OFF) && configured
            && a >= ADDR_MIN && a <= ADDR_MAX && a != own_addr) {
            hal_lock();
            if (rxq_r != rxq_w) {           /* somebody was faster */
                hal_unlock();
                msg_nn('k', a, 3);
                break;
            }
            status = 0;
            hal_unlock();
            partner = a;
            called_out = true;
            want_connect = true;
            go(S_CALLING);
        } else {
            msg_nn('k', a, 3);
        }
        break;
    case 'S':
        a = (uint8_t)arg();
        if (a >= ADDR_MIN && a <= ADDR_MAX) want_query = a;
        break;
    case 'A':                               /* connection established */
        if (state != S_DIALLING) break;
        t_bus = 0;
        if (new_handshake) {
            send_if(OP_IF_BUSY, partner, CMD_ACTIVATE);
            go(S_WAIT_ACK);
        } else {
            send_if(OP_IF_BUSY, partner, CMD_ACTIVATE_ACK);
            hold_ticks = (uint32_t)hold_ms * (1000u / TICK_US);
            go(S_CONNECTED);
            msg('o');
        }
        break;
    case 'T':                               /* 5 bit codes, two hex digits each */
        if (state != S_CONNECTED) break;
        for (i = 1; line[i] && line[i + 1]; i = (uint8_t)(i + 2)) {
            int8_t h = hex(line[i]), l = hex(line[i + 1]);
            if (h < 0 || l < 0 || tx_count() >= TXQ - 1) break;
            txq[txq_w] = (uint8_t)(((h << 4) | l) & 0x1F);
            txq_w = (uint8_t)((txq_w + 1u) % TXQ);
        }
        msg_n('b', tx_count());
        break;
    case 'X':
        disconnect();
        break;
    case 'U':                               /* date and time */
        time_buf[0] = 'c'; time_buf[1] = 'l'; time_buf[2] = 'k';
        for (i = 3; i < sizeof time_buf; i++) time_buf[i] = (uint8_t)arg();
        want_time = true;
        break;
    default:
        msg('?');
        break;
    }
}

void core_host_byte(uint8_t c)
{
    if (c == '\r') return;
    if (c != '\n') {
        if (line_len < LINE - 1) line[line_len++] = (char)c;
        else line_bad = true;
        return;
    }
    if (!line_bad && line_len >= 4 && line[line_len - 3] == '*') {
        uint8_t i, sum = 0;
        int8_t h = hex(line[line_len - 2]), l = hex(line[line_len - 1]);
        for (i = 0; i < line_len - 3; i++) sum ^= (uint8_t)line[i];
        if (h >= 0 && l >= 0 && sum == (uint8_t)((h << 4) | l)) {
            line[line_len - 3] = 0;
            host_command();
        } else {
            msg('?');
        }
    } else if (line_len || line_bad) {
        msg('?');
    }
    line_len = 0;
    line_bad = false;
}

/* Report p0 on release after a short push, p1 as soon as a push is long */
void core_key(bool down)
{
    static uint16_t t_change, t_down;
    static bool is_down;
    if (down == is_down) {
        t_change = 0;
    } else if (++t_change >= T_KEY) {
        t_change = 0;
        is_down = down;
        if (down) t_down = 0;
        else if (t_down < T_KEY_LONG) msg_n('p', 0);
    }
    if (is_down && t_down < T_KEY_LONG && ++t_down == T_KEY_LONG) msg_n('p', 1);
}

/* ------------------------------------------------------------------ */

static void serialise(void)
{
    if (tx_n == 0) {
        if (hold_ticks) {
            hold_ticks--;
            return;
        }
        if (txq_r == txq_w) return;
        tx_bits = txq[txq_r];
        txq_r = (uint8_t)((txq_r + 1u) % TXQ);
        tx_n = 1;
        tx_mark = false;
        tx_acc = 0;
        tx_len = bit_us;
        return;
    }
    tx_acc += TICK_US;
    if (tx_acc < tx_len) return;
    tx_acc -= tx_len;                       /* keep remainder: no drift */
    tx_n++;
    if (tx_n <= 6) {
        tx_mark = tx_bits & 1;
        tx_bits >>= 1;
    } else if (tx_n == 7) {
        tx_mark = true;
        tx_len = (uint16_t)(bit_us + bit_us / 2);
    } else {
        tx_n = 0;
        msg_n('b', tx_count());
        t_buffer = 0;
    }
}

static void deserialise(void)
{
    bool mark = rx_mark;
    if (rx_n == 0) {
        if (!mark) {
            rx_n = 1;
            rx_acc = 0;
            rx_wait = (uint16_t)(bit_us + bit_us / 2);
            rx_bits = 0;
        }
        return;
    }
    if (rx_n == 7) {
        if (mark) rx_n = 0;
        return;
    }
    rx_acc += TICK_US;
    if (rx_acc < rx_wait) return;
    rx_acc -= rx_wait;
    rx_wait = bit_us;
    if (rx_n <= 5) {
        if (mark) rx_bits |= (uint8_t)(1u << (rx_n - 1));
        rx_n++;
    } else if (mark) {
        rx_n = 0;
        put('t'); put_hex(rx_bits); msg_end();
    } else {
        rx_n = 7;                           /* no stop bit: ignore */
    }
}

static void count(uint16_t *t) { if (*t != 0xFFFF) (*t)++; }

void core_tick(void)
{
    count(&t_bus); count(&t_host); count(&t_sent); count(&t_state); count(&t_buffer);
    count(&t_on);
    if (++blink >= T_BLINK) blink = 0;
    if (bus_alive) {
        bus_alive = false;
        t_bus = 0;
    }

    if (state == S_CONNECTED) {
        serialise();
        deserialise();
        set_status();
        if (t_buffer >= T_BUFFER) {
            t_buffer = 0;
            msg_n('b', tx_count());
        }
    }

    if (host_ok && t_host >= T_HOST_LOST) {
        host_ok = false;
        enabled = false;
        if (in_call()) disconnect(); else go_idle();
    }
    if (state == S_DISCONNECT) {
        if (t_state >= T_DISCONNECT) {
            ended(0);
        } else if (disconn_open && t_state >= T_CROSSING) {
            disconn_open = false;           /* nothing came: our turn */
            send_if(OP_IF_BUSY, partner, CMD_DISCONN);
        }
    } else if (in_call() && !want_connect && job != J_CONNECT && t_bus >= T_BUS_LOST) {
        send_if(OP_IF_BUSY, partner, CMD_DISCONN);
        ended(2);
    }
}

void core_poll(void)
{
    if (job != J_NONE) {
        uint8_t st = 0;
        uint8_t r = hal_bus_result(&st);
        if (r != BUS_BUSY) job_done(r, st);
    }
    while (rxq_r != rxq_w) {
        uint8_t b = rxq[rxq_r];
        rxq_r = (uint8_t)((rxq_r + 1u) % RXQ);
        bus_command(b);
    }
    if (job == J_NONE) start_job();
    show_leds();
}

void core_init(void)
{
    state = S_OFF;
    status = 0;
    t_on = 0;
    rx_mark = tx_mark = sent_mark = sent_repeat = true;
    msg('r');
}
