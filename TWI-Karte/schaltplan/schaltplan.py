"""Zeichnet doc/TWI-Karte_Nano_Schaltplan.svg. Start: python3 TWI-Karte/schaltplan/schaltplan.py"""
import os
o=[]
def a(s): o.append(s)
def line(*p,c=''): a('<polyline points="%s"%s/>'%(' '.join('%g,%g'%q for q in p),c))
def text(x,y,t,c='',an='start'): a('<text x="%g" y="%g" text-anchor="%s"%s>%s</text>'%(x,y,an,' class="%s"'%c if c else '',t))
def dot(x,y): a('<circle cx="%g" cy="%g" r="4" fill="#000"/>'%(x,y))
def gnd(x,y):
    line((x,y),(x,y+14)); line((x-14,y+14),(x+14,y+14)); line((x-9,y+20),(x+9,y+20)); line((x-4,y+26),(x+4,y+26))
def box(x,y,w,h,f='#fff'): a('<rect x="%g" y="%g" width="%g" height="%g" fill="%s"/>'%(x,y,w,h,f))
W,H=1120,760
a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="Schaltplan TWI-Karte mit Arduino Nano">'%(W,H,W,H))
a('<style>text{font-family:Arial,Helvetica,sans-serif;font-size:16px;fill:#000}.t{font-size:22px;font-weight:bold}.b{font-weight:bold}.s{font-size:14px}.r{fill:#b00000;font-size:14px}polyline,rect,circle,path{stroke:#000;stroke-width:2;stroke-linejoin:round}polyline{fill:none}</style>')
a('<rect width="%d" height="%d" fill="#fff" style="stroke:none"/>'%(W,H))
text(30,40,'TWI-Karte mit Arduino Nano v3','t')
# bus connector
box(40,110,170,350,'#eef3fa'); text(125,138,'i-Telex-Bus','b','middle'); text(125,158,'Stecker SV9','s','middle')
for y,p,n in ((210,'5','+5 V'),(290,'10','SDA'),(340,'9','SCL'),(410,'7','GND')):
    text(55,y+6,n); text(200,y+6,p,'b','end')
# nano
box(470,110,190,370,'#eef7ee'); text(565,138,'Arduino Nano v3','b','middle'); text(565,158,'ATmega328P, 16 MHz','s','middle')
for y,n in ((210,'5V'),(290,'A4'),(340,'A5'),(410,'GND')): text(480,y+6,n,'b')
for y,n in ((210,'D10'),(260,'A1'),(310,'A2'),(360,'A3'),(430,'A0')): text(650,y+6,n,'b','end')
# wires left
line((210,210),(310,210)); line((346,210),(470,210))
a('<path d="M310 192 L310 228 L346 210 Z" fill="#fff"/>')
line((338,198),(338,192),(346,192),(346,228),(354,228),(354,222))
text(330,178,'D1  1N5819','b','middle'); text(330,252,'Ring (Kathode) zum Nano','s','middle')
line((210,290),(470,290)); line((210,340),(470,340)); line((210,410),(470,410))
dot(340,410); gnd(340,410)
# right side
rail=970
for y,r,v,col,name in ((210,'R1','270 Ω','#e02020','rot'),(260,'R2','270 Ω','#f0c000','gelb'),(310,'R3','270 Ω','#20a040','grün'),(360,'R4','1,5 kΩ','#2060e0','blau')):
    line((660,y),(710,y)); box(710,y-9,56,18); text(738,y-15,r+'  '+v,'s','middle')
    line((766,y),(840,y)); a('<path d="M840 %g L840 %g L866 %g Z" fill="%s"/>'%(y-13,y+13,y,col)); line((866,y-13),(866,y+13)); line((866,y),(rail,y)); dot(rail,y)
    for dx in (0,9):
        line((856+dx,y-15),(865+dx,y-25)); a('<path d="M%g %g l-6 1 l5 5 Z" fill="#000" style="stroke-width:1"/>'%(867+dx,y-27))
    text(rail+18,y+6,'H%s %s'%(r[1],name))
line((660,430),(800,430)); a('<circle cx="804" cy="430" r="4" fill="#fff"/>'); a('<circle cx="852" cy="430" r="4" fill="#fff"/>')
line((800,416),(856,416)); line((828,416),(828,402)); line((818,402),(838,402)); line((856,430),(rail,430)); dot(rail,430)
text(828,460,'S1  Taster','s','middle')
line((rail,210),(rail,480)); gnd(rail,480)
# usb
box(515,480,100,34,'#ddd'); text(565,503,'USB','b','middle')
line((565,514),(565,580)); text(580,540,'USB-Datenkabel','s'); text(580,558,'mit OTG-Adapter','s')
box(455,580,220,60,'#fbeeee'); text(565,606,'Raspberry Pi Zero 2 W','b','middle'); text(565,627,'Buchse "USB", nicht "PWR IN"','s','middle')
text(40,500,'Achtung: SV9 führt an den Pins','r'); text(40,520,'1 bis 4 +12 V. Diese Spannung','r'); text(40,540,'zerstört den Nano.','r')
for i,t in enumerate(('D1 darf nicht fehlen: Ohne D1 speist der Raspberry Pi bei ausgeschalteter Anlage die +5 V der ganzen Anlage.',
 'Keine Pull-up-Widerstände an SDA und SCL: Sie sitzen schon auf der Stromversorgungskarte der Anlage.',
 'LEDs: Das lange Bein (Anode) gehört zum Vorwiderstand, das kurze (Kathode) an GND.')): text(40,680+i*24,t,'s')
a('</svg>'); open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'doc', 'TWI-Karte_Nano_Schaltplan.svg'),'w',encoding='utf-8',newline='\n').write('\n'.join(o)+'\n')
