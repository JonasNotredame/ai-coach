# Trainingsregels

Deze regels bepalen welk type training vandaag/morgen passend is, gebaseerd
op CTL (Fitness), ATL (Vermoeidheid) en TSB (Vorm).

- TSB < -20: Verplichte rustdag of zeer lichte Z1 actief herstel (max 30m).
- TSB tussen -20 en -10: Lage intensiteit, Z1/Z2 duurrit, geen intervallen.
- TSB tussen -10 en 5: Normale trainingsbelasting toegestaan, inclusief
  Z3/Z4 intervallen passend bij het doel van de atleet.
- TSB tussen 5 en 15: Goede vorm, ideaal moment voor een pittige
  intervaltraining of wedstrijdsimulatie.
- TSB > 15: Mogelijk detraining; verhoog het trainingsvolume of plan een
  langere duurrit om CTL op te bouwen.

Algemene regels:

- Nooit twee opeenvolgende dagen met hoge intensiteit (Z4+) plannen.
- Maximaal 2x krachttraining per week
- Bouw CTL geleidelijk op: vermijd week-op-week stijgingen van meer dan 5-8.
- Respecteer de voorkeursrustdag uit het profiel.
- Sluit elke training af met een korte uitfietsfase in Z1.

## Seizoensperiodisering

De seizoensfase wordt automatisch bepaald op basis van het aantal weken tot de
`doeldatum` in het profiel (nooit handmatig instellen):

- Meer dan 10 weken te gaan -> **Basisfase**
- 4 tot 10 weken te gaan -> **Opbouwfase**
- 3 weken of minder te gaan -> **Piekfase**

- **Basisfase**: Lage tot gematigde intensiteit, focus op aeroob duurvermogen.
  Slechts 1 kwaliteitsblok per week op de fiets (dinsdag), een Z3-blok dat
  wekelijks progressief opbouwt (zie 'Progressieve opbouw' hieronder). De
  vrijdag-interval-slot wordt in deze fase automatisch een rustige duurrit in
  Z2 (56-75% FTP) in plaats van een intervaltraining - deze mag optioneel een
  paar korte sprints bevatten (bv. 4-6x15-20sec maximaal, ruim hersteld
  ertussen) voor neuromusculair onderhoud, zonder de aerobe insteek te
  verstoren.
- **Opbouwfase**: Hogere intensiteit toegestaan op beide interval-dagen
  (dinsdag en vrijdag), bv. 4-6x4-8min op 91-120% FTP (Z4/Z5).
- **Piekfase**: Kortere, scherpere intervallen met volledig herstel ertussen,
  gericht op wedstrijdspecifieke inspanningen (bv. 30/30's, sprints, 105-150% FTP).

### Zaterdag: de lange duurrit

Zaterdag (`lange_duurrit`) is de hoofdtraining van de week qua volume, los van
de seizoensfase: 2.5-3.5u, overwegend Z2. Dit hoeft niet altijd een pure
duurrit te zijn - het mag ook een tempo-/Z3-blok bevatten, bv. "2u Z2 gevolgd
door 3x10min Z3" of "3u Z2 met een afsluitend blok van 20min Z3". Varieer dit
van week tot week in plaats van telkens exact hetzelfde te plannen.

## Progressieve opbouw

Elke week moet het volume en/of de intensiteit licht toenemen t.o.v. de vorige
week, tot de volgende seizoensfase wordt bereikt (progressive overload). Dit
geldt voor intervallen, duurritten en krachttraining:

- Vertrek van `recente_intervalopbouw` in het profiel als uitgangspunt voor de
  eerstvolgende week, en bouw van daaruit verder op (bv. iets langere
  intervallen, iets meer herhalingen, of iets hogere wattage/RPE).
- Verhoog de duur van de lange duurrit (zaterdag) geleidelijk.
- Verhoog bij krachttraining het aantal herhalingen, sets of de RPE t.o.v. de
  vorige gelijkaardige sessie.
- Hoeveel een week in totaal aan fiets- en gymuren bevat, wordt NIET door een
  vast getal bepaald, maar door de `doeldatum` in het profiel: hoe meer weken
  er nog resten tot die datum, hoe geleidelijker je opbouwt; naarmate de
  doeldatum en een nieuwe seizoensfase dichterbij komen, mag volume en
  intensiteit sneller toenemen.

## Specificiteit van trainingen

Elke fietstraining MOET concrete vermogens in watt bevatten, berekend vanuit de
meegegeven FTP en vermogenszones. Gebruik nooit enkel een zone-naam zonder getallen.

- Goed voorbeeld: "3x10min @ 225W (90% FTP), 5min Z2 herstel tussen de blokken"
- Fout voorbeeld: "10min Z4 intervallen"

Een krachttraining moet concrete oefeningen, sets en reps bevatten, bv.
"4x8 Squat @ RPE 7-8, 3x10 Romanian Deadlift @ RPE 7".
