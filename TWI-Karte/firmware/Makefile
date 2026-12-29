# TWI Pi-Telex: firmware of the TWI-Karte (ATmega328P)
#   make              builds both files:
#                       hex/TWI-Karte_m328p_v2.hex  i-Telex card, version 2.x
#                       hex/TWI-Karte_nano.hex      Arduino Nano v3
#   make flash        writes the firmware of the i-Telex card via ISP
#   make flash-nano   writes the firmware of the Nano via USB
#                     (PORT=/dev/ttyUSB0, NANO_BAUD=115200 or 57600)
CC      = avr-gcc
OBJCOPY = avr-objcopy
CFLAGS  = -std=gnu11 -Os -Wall -Wextra -funsigned-char -ffunction-sections \
          -fdata-sections -flto -mrelax -Wl,--gc-sections -mmcu=atmega328p
PROGRAMMER ?= usbasp
PORT       ?= /dev/ttyUSB0
NANO_BAUD  ?= 115200
HEX     = hex/TWI-Karte_m328p_v2.hex
HEXNANO = hex/TWI-Karte_nano.hex

all: $(HEX) $(HEXNANO)

$(HEX): BOARD = -DF_CPU=6144000UL
$(HEXNANO): BOARD = -DF_CPU=16000000UL -DNANO

$(HEX) $(HEXNANO): main.c core.c core.h Makefile
	@mkdir -p hex
	$(CC) $(CFLAGS) $(BOARD) main.c core.c -o $@.elf
	$(OBJCOPY) -O ihex -R .eeprom $@.elf $@
	avr-size $@.elf
	@rm $@.elf

flash: $(HEX)
	avrdude -c $(PROGRAMMER) -p m328p -U flash:w:$(HEX):i

flash-nano: $(HEXNANO)
	avrdude -c arduino -p m328p -P $(PORT) -b $(NANO_BAUD) -U flash:w:$(HEXNANO):i

clean:
	rm -rf hex

.PHONY: all flash flash-nano clean
