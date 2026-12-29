/* Runs a finished firmware file (hex) of the TWI-Karte in the ATmega328P
 * emulator avr8js and checks registers, timing, link and bus. This covers
 * main.c, which the other tests replace by hal_sim.c.
 *
 *   npm install avr8js
 *   node emulator.js ../../firmware/hex/TWI-Karte_nano.hex 16000000
 *   node emulator.js ../../firmware/hex/TWI-Karte_m328p_v2.hex 6144000
 *
 * Not covered: arbitration, clock stretching, boot loader, USB.
 * AVR8JS may name the module if it isn't installed here.
 */
const fs = require('fs');
const A = require(process.env.AVR8JS || 'avr8js');
const [, , hexfile, hz] = process.argv;
const F = +hz, VERBOSE = process.argv.includes('-v');
const TWSR = 0xB9, TWAR = 0xBA, TWDR = 0xBB, TWCR = 0xBC;

const flash = new Uint8Array(32768).fill(255);
for (const l of fs.readFileSync(hexfile, 'latin1').split(/\r?\n/)) {
  if (l[0] !== ':') continue;
  const b = Buffer.from(l.slice(1), 'hex');
  if (b[3] === 0) flash.set(b.subarray(4, 4 + b[0]), b.readUInt16BE(1));
}
const cpu = new A.CPU(new Uint16Array(flash.buffer));
const clock = new A.AVRClock(cpu, F);
new A.AVRWatchdog(cpu, A.watchdogConfig, clock);
new A.AVRTimer(cpu, A.timer0Config); new A.AVRTimer(cpu, A.timer1Config);
const pb = new A.AVRIOPort(cpu, A.portBConfig), pc = new A.AVRIOPort(cpu, A.portCConfig);
const uart = new A.AVRUSART(cpu, A.usart0Config, F), twi = new A.AVRTWI(cpu, A.twiConfig, F);
const ms = () => cpu.cycles / F * 1000;
const after = (cycles, f) => cpu.addClockEvent(f, cycles);

let events = [], restarts = 0;
const note = (kind, x) => { events.push([ms(), kind, x]); if (VERBOSE) console.log(ms().toFixed(2), kind, x); };

/* --- corrections: avr8js differs from the data sheet ------------------- */
uart.UDRE.constant = true; twi.TWI.constant = true; // interrupt does not clear these flags
cpu.data[TWCR] &= ~0x80; cpu.clearInterrupt(twi.TWI); cpu.data[TWSR] = 0xF8;
const byteTime = () => 9 * F / twi.sclFrequency;
const status = () => cpu.data[TWSR] & 0xF8;
const setStatus = s => { cpu.data[TWSR] = (cpu.data[TWSR] & 3) | s; };
function begin() { twi.busy = true; after(byteTime() / 9, () => { twi.busy = false; twi.updateStatus(0x08); }); }
function idle() { setStatus(0xF8); if ((cpu.data[TWCR] & 0x24) === 0x24) begin(); }
twi.completeStop = () => { twi.busy = false; cpu.data[TWCR] &= ~0x10; idle(); };
cpu.writeHooks[TWSR] = v => { cpu.data[TWSR] = status() | (v & 3); return true; };  // status is read only
const writeTWCR = cpu.writeHooks[TWCR];
cpu.writeHooks[TWCR] = v => {
  const s = status(), slave = s === 0x60 || s === 0x80 || s === 0x88 || s === 0xA0;
  if (v & 0x80 && slave) {
    cpu.data[TWCR] = v; cpu.clearInterruptByFlag(twi.TWI, v); cpu.data[TWCR] &= ~0x80;
    if (s !== 0x60) idle();
    return true;
  }
  if (!(v & 0x80)) {                                // START without TWINT
    const flag = cpu.data[TWCR] & 0x80;
    cpu.data[TWCR] = v | flag; cpu.updateInterruptEnable(twi.TWI, v);
    if ((v & 0x24) === 0x24 && s === 0xF8 && !twi.busy && !flag) begin();
    return true;
  }
  const r = writeTWCR(v); cpu.data[TWCR] &= ~0x80; return r;
};

/* --- surroundings: another card, piTelex, LEDs ------------------------- */
const cards = { 44: 0x80 };     // number: status
let address = 0, line = '', leds = '';
twi.eventHandler = {
  start() { after(byteTime() / 9, () => twi.completeStart()); },
  stop() { after(byteTime() / 9, () => twi.completeStop()); },
  connectToSlave(a) { address = a; after(byteTime(), () => twi.completeConnect(a in cards)); },
  writeByte(v) { note('bus' + address, v); after(byteTime(), () => twi.completeWrite(false)); },
  readByte() { after(byteTime(), () => twi.completeRead(cards[address])); }
};
uart.onByteTransmit = c => { if (c === 10) { note('msg', line.split('*')[0]); line = ''; } else line += String.fromCharCode(c); };
const showLeds = () => {
  const s = [pb.pinState(2) === 1 ? 'r' : '', pc.pinState(1) === 1 ? 'y' : '', pc.pinState(2) === 1 ? 'g' : '', pc.pinState(3) === 1 ? 'b' : ''].join('');
  if (s !== leds) { leds = s; note('led', s); }
};
pb.addListener(showLeds); pc.addListener(showLeds);
const button = down => pc.setPin(0, !down);
button(false);

const queue = [];
let nextByte = 0, heartbeat = 1000, alive = true;
function host(p) {
  let x = 0;
  for (const c of p) x ^= c.charCodeAt(0);
  for (const c of p + '*' + x.toString(16).toUpperCase().padStart(2, '0') + '\n') queue.push(c.charCodeAt(0));
}
function run(t) {
  const end = cpu.cycles + t * F / 1000;
  while (cpu.cycles < end) {
    A.avrInstruction(cpu); cpu.tick();
    if (cpu.pc === 0) restarts++;
    if (queue.length && cpu.cycles >= nextByte) { uart.writeByte(queue.shift(), true); nextByte = cpu.cycles + F / 3840; }
    if (alive && ms() >= heartbeat) { heartbeat += 1000; host('H'); }
  }
}
/* packet from the other card */
function receive(v) {
  for (let i = 0; i < 2000 && (twi.busy || status() !== 0xF8); i++) run(0.05);
  cpu.data[TWDR] = cpu.data[TWAR] & 0xFE; setStatus(0x60); cpu.setInterruptFlag(twi.TWI); run(0.35);
  cpu.data[TWDR] = v; setStatus(0x88); cpu.setInterruptFlag(twi.TWI); run(0.1);
}

/* --- checks ------------------------------------------------------------ */
let failed = 0;
function check(name, ok, info) { console.log((ok ? 'ok    ' : 'FAILED ') + name + (info === undefined ? '' : '  ' + info)); if (!ok) failed++; }
const msgs = () => events.filter(e => e[1] === 'msg').map(e => e[2]);
const bus = () => events.filter(e => e[1] === 'bus44').map(e => e[2]);
const next = () => { events = []; };

run(1300);
check('baud rate', Math.abs(uart.baudRate / 38400 - 1) < 0.005, uart.baudRate);
check('bus clock', Math.abs(twi.sclFrequency / 30000 - 1) < 0.05, twi.sclFrequency.toFixed(0));
check('lamp test', events.filter(e => e[1] === 'led' && e[2].length === 1).map(e => e[2]).join('') === 'rygbr');
check('asks for configuration', msgs().includes('r'));
next(); host('V'); host('C109,1500,0'); run(400); host('E1'); run(300);
check('configuration', msgs().join(' ').match(/^v\d+ c109,0$/), msgs().join(' '));
check('address', cpu.data[TWAR] >> 1 === 109);
check('ready: LEDs off', leds === '');
next(); button(true); run(200); button(false); run(200); button(true); run(1000); button(false); run(100);
check('button', msgs().join() === 'p0,p1');

next(); host('K44'); run(300); cards[44] = 0x20; receive(0xA5); run(300);
check('call to extension', bus()[0] === 109 && bus()[1] === 0xA3 && msgs().includes('k44,0') && msgs().includes('o'));
run(1500); next(); host('T150A'); run(450);
const edges = events.filter(e => e[1] === 'bus44' && (e[2] === 0x93 || e[2] === 0x9C)).map(e => e[0]);
const steps = edges.slice(1).map((t, i) => t - edges[i]);
check('50 baud', steps.length === 11 && steps.every((s, i) => i === 5 || Math.abs(s / 20 - Math.round(s / 20)) < 0.02), steps.map(s => s.toFixed(1)).join(' '));
next(); host('X'); run(200); check('disconnect', bus().includes(0xAA)); receive(0xAC); cards[44] = 0x80; run(500);
check('disconnected', msgs().some(m => m[0] === 'x') && leds === '', msgs().join(' '));

next(); cards[44] = 0x00; receive(44); receive(0xA3); run(700);
check('extension calls', msgs().includes('i44') && msgs().includes('a') && bus().includes(0xA6), msgs().join(' '));
receive(0xB0 + 7); run(100); check('digit', msgs().includes('w7'));
next(); cards[44] = 0x20; host('A'); run(300); check('call accepted', bus().includes(0xA5) && msgs().includes('o'), msgs().join(' '));
run(1500); next();
for (const b of [0, 0, 1, 0, 1, 0, 1]) { const t = ms(); receive(b ? 0x9C : 0x93); run(20 - (ms() - t)); }   // R
run(100); check('typed character', msgs().includes('t0A'), msgs().join(' '));
receive(0xAA); cards[44] = 0x80; run(500); check('extension disconnects', bus().includes(0xAC) && msgs().some(m => m[0] === 'x'), msgs().join(' '));

alive = false; run(6000); check('piTelex missing: red', leds === 'r');
restarts = 0; cpu.progMem[0x3000] = 0xCFFF; cpu.pc = 0x3000;    // endless loop
run(2500); check('watchdog restarts', restarts === 1 && leds === 'r');
console.log(failed ? failed + ' FAILED' : 'all passed');
process.exit(failed ? 1 : 0);
