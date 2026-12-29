# TWI Pi-Telex: firmware of the TWI-Karte
#   make                     builds all variants into ./hex
#   make flash HEX=hex/...   writes the firmware via ISP
CC      = avr-gcc
OBJCOPY = avr-objcopy
CFLAGS  = -std=gnu11 -Os -Wall -Wextra -funsigned-char -ffunction-sections \
          -fdata-sections -flto -mrelax -Wl,--gc-sections -DF_CPU=6144000UL
PROGRAMMER ?= usbasp
PART       ?= m328p
HEX        ?= hex/TWI-Karte_m328p_v2.hex

ALL = hex/TWI-Karte_m328p_v2.hex hex/TWI-Karte_m168p_v2.hex \
      hex/TWI-Karte_m328p_v1.hex hex/TWI-Karte_m168p_v1.hex

all: $(ALL)

hex/TWI-Karte_m%.hex: main.c core.c core.h Makefile
	@mkdir -p hex
	$(CC) $(CFLAGS) -mmcu=atmega$(firstword $(subst _, ,$*)) \
	  -DPLATINE=$(if $(findstring v2,$*),21,13) main.c core.c -o hex/$*.elf
	$(OBJCOPY) -O ihex -R .eeprom hex/$*.elf $@
	avr-size hex/$*.elf
	@rm hex/$*.elf

flash:
	avrdude -c $(PROGRAMMER) -p $(PART) -U flash:w:$(HEX):i

clean:
	rm -rf hex

.PHONY: all flash clean
