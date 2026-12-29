# TWI Pi-Telex: firmware of the TWI-Karte (ATmega328P, card version 2.x)
#   make            builds hex/TWI-Karte_m328p_v2.hex
#   make flash      writes the firmware via ISP
CC      = avr-gcc
OBJCOPY = avr-objcopy
CFLAGS  = -std=gnu11 -Os -Wall -Wextra -funsigned-char -ffunction-sections \
          -fdata-sections -flto -mrelax -Wl,--gc-sections -DF_CPU=6144000UL \
          -mmcu=atmega328p
PROGRAMMER ?= usbasp
HEX     = hex/TWI-Karte_m328p_v2.hex

all: $(HEX)

$(HEX): main.c core.c core.h Makefile
	@mkdir -p hex
	$(CC) $(CFLAGS) main.c core.c -o hex/firmware.elf
	$(OBJCOPY) -O ihex -R .eeprom hex/firmware.elf $@
	avr-size hex/firmware.elf
	@rm hex/firmware.elf

flash: $(HEX)
	avrdude -c $(PROGRAMMER) -p m328p -U flash:w:$(HEX):i

clean:
	rm -rf hex

.PHONY: all flash clean
