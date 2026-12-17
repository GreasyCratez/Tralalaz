# Tralalaz: design notes

Modelled on the Bananana Effects **TARARIRA** arpeggiator pedal (firmware 1.4). Sources, read 2026-12-09: the maker's
online manual (https://banananaeffects.com/pages/manual_tararira, including its pictures of the envelopes, the
divisions and the display) and product page (https://banananaeffects.com/products/tararira), and the user's
straight-on product photo (`briefs/Tralalaz-ref/photo_front.png` in the SDK checkout). Nothing of the maker's is
shipped: no firmware, artwork, logo or text.

**Tone3000 checked 2026-12-09** (built-in browser, waiting for the results to load): "tararira", "bananana", "banana"
and "arpeggiator" find no NAM capture or IR of this pedal or anything by its maker. None could exist: a step sequence
of pitch shifts changes all the time, and a capture is a frozen, time-invariant snapshot. No capture or IR used; the
sound is voiced by the manual.

## What the pedal does (manual summary) and what we did with it

| Pedal | Tralalaz |
|---|---|
| VOLUME knob, pages MASTER / DRY / WET / OPTION | Volume (0), Dry (1), Wet (2), Option (3): square-law levels, 100 = unity |
| OPTION per mode: Normal Filter, Organ 5th Mix, Hold Root Mix, Square Root Mix, Sine Oct Mix | the same; Sine Hold also Oct Mix; Glitch and Toy Box (the manual gives them no option) get the tone filter (our reading) |
| MODE: Normal, Sine, Organ, Sine Hold, Hold, Glitch, Square, Toy Box | Mode (4), same order as the manual |
| SCALE: 27 + User 1-3 | Scale (5): see "Scales" below |
| SFX: 2x, Once, Reverse, Skip, Pause, Gallop, Retrigger, Freeze, Momentary Random | Seq FX (6) chooses, Seq FX Sw (23) is the footswitch |
| BPM 60-400 | BPM (7) |
| DIVIDE (the manual's picture: quarter, eighths, swung eighths, eighth triplets, sixteenths, swung sixteenths, sextuplets) | Divide (8): 1/4, 1/8, 1/8 Swing, 1/8 Trip, 1/16, 1/16 Swing, 1/16 Trip |
| STEP 1-8 | Steps (9) |
| SEQUENCE knob: edit a step (pitch from the scale; an "OCT" flag on the display), hold for scroll mode | Step 1..8 (11-18): Rest, Lo1..Lo8, 1..8, Hi1..Hi8 = a scale slot in the octave below, the middle or above; scroll mode = Rotate (10) |
| CLOCK: internal, MIDI clock, MIDI note, expression, touch key | Clock (19): Internal or MPC (the MPC's tempo and song position). MIDI note and expression control: not possible (effects get no MIDI on the MPC, no expression input) |
| RANDOM | Random (20) |
| ENVELOPE: Sustain, Staccato, Fade Out, Fade In (the manual's picture) | Envelope (21) |
| ACTIVE / BYPASS, short press latch, long press momentary | Active (22), latching on the touch screen |
| TAP TEMPO (quarter notes); hold = Quick Change | Tap (24): every change of the switch is a tap (works latched or momentary). Quick Change: no (presets are the MPC's programs) |
| PATCH / BANK SAVE, 9 slots | not implemented: the MPC's own program list holds the presets (18 factory programs) |
| 8 touch keys: touch a dot to play that pitch, overrides the sequencer | Key 1..8 (25-32): the latest key pressed plays its scale slot (middle octave) until released |
| User scale edit: 8 notes, two octaves down to a 5th up | U1..U3 Note 1..8 (33-56), -24..+19 semitones |
| (none) | Glide (57, ours): portamento between steps |

## Scales (our reading)

The manual names 16 scales (7 church modes, 4 tonal, 5 non-tonal) and counts 27; its display shows "Ionian UP".
7 x 2 + 4 x 2 + 5 = 27, so we read it as: church modes and tonal scales come **Up** and **Dn**, the non-tonal ones
once. Placement of the 8 slots (written in `src/tll_scales.h`):
- **Up**: slot 1 = the root, rising, as the manual lists them bottom to top; if the top slot would be above +19 (the
  user scales' ceiling), the list moves down an octave. Ionian Up = 0 2 4 5 7 9 11 12; Major & 5th Up = -12 -8 -5 0 4
  7 12 16.
- **Dn**: slot 1 = the root, falling through the scale's notes (Ionian Dn = C B A G F E D C); if the bottom would be
  under -24, the list moves up an octave.
- **Non-tonal**: moved down from the root in octaves until the top is at or under +19. Oct & 5th then spans exactly
  -24..+19, the same range the manual gives the user scales: the reason we trust this placement.
Lo / Hi step values add -12 / +12 and fold back into +-24.

## Modes (our readings in italics)

- **Normal**: the pitch shifter; Option = tone filter (*64 flat, under it a low-pass closing to 500 Hz, over it a
  high-pass opening to 1.6 kHz*).
- **Sine**: a YIN pitch tracker on the input (decimated to ~12 kHz, 50 Hz..1 kHz, one analysis every ~10 ms, its lags
  spread over the following samples) drives a sine at the step's pitch; amplitude follows the input. Option = the
  sine an octave below. Mono input only, as on the pedal.
- **Organ**: the shifter plus a second one a 5th above it; Option = the 5th's level.
- **Sine Hold**: like Sine, but the first steady note after the pedal is engaged (or the mode chosen) is held for
  ever: *it is caught once the tracker is confident for 60 ms*.
- **Hold**: *a 0.32 s loop* of the sound playing when the pedal is engaged (*if nothing is playing, the next note,
  once it has rung for 0.32 s*), looped with an 80 ms crossfade and shifted through the sequence; Option = the loop
  unshifted ("root").
- **Glitch**: at every step *the last step's worth of input (20-500 ms)* is replayed at one of 8 speeds chosen by the
  step's slot: *+1, +2, +0.5, -1, -2, -0.5, +1 in quarter-length stutters, +1.5*.
- **Square**: *the input low-passed at 1.4 kHz and driven into a square (tanh, gain normalised to the input's level),
  then shifted and low-passed at 5.2 kHz*; Option = the unshifted square.
- **Toy Box**: *each step fires one of 8 mini effects, chosen by the step's slot*: Oct Up, Oct Down, Ring (330 Hz
  times the step's pitch ratio), Crush, Trem (14 Hz), Reverse, Sweep (a low-pass falling across the step), Stutter.

## The pitch shifter

A delay-line tap read at the shifted speed. When it reaches the end of its line it splices to a new tap, chosen by a
correlation search (96 samples, every second candidate over 13.5 ms, then refined) and crossfaded over 10 ms. Periodic
input splices a whole number of periods apart, so there is no phase slip: measured on a 220 Hz sine, every interval
lands within about 1 cent (the first version, the plain two-tap Doppler shifter, was 15-70 cents off on pure tones).
Chords splice where they match best. Window 36 ms; latency about 18 ms on average.

## The sequencer clock

A position in quarter notes, advanced every sample at the tempo (the MPC's while Clock = MPC and the host reports one,
else a tap tempo, else the BPM knob; moving the BPM knob takes the tempo back from a tap). While the MPC plays, the
position *is* the MPC's song position, so steps land on the grid, and the sequence starts from step 1 when the MPC
starts. Straight divisions tick every 1/n of a quarter; swung ones split a pair 2/3 + 1/3; Gallop alternates a step
and a half step the same way. Seq FX: 2x doubles the grid, Once stops on the last step, Reverse walks back, Skip
jumps two, Pause and Freeze stay on the step (Freeze also holds the envelope open), Retrigger jumps to step 1 on every
press, Momentary Random randomises while the switch is on. Random never plays the same step twice in a row.

Envelopes, per step: Sustain (open), Staccato (open for 45 % of the step), Fade Out, Fade In (cut 3 % before the next
step), all through a 2.5 ms slew so nothing clicks.

## BENT (GC-67)

Eight appended parameters; with Bend off the output is bit-identical to the stock pedal (tested in all 8 modes with
every bend turned up). Bends use their own random generator.

| Bend | Circuit act | What it does |
|---|---|---|
| Grain | the shifter's window cap swapped and wobbling | splices land where they fall (no search) and fade faster; the window breathes: warble, stutter, buzz |
| Slew | the step clock's glide cap leaks | a sprung, under-damped pitch: every step swoops in and overshoots |
| Jitter | a dirty timing cap | steps stall, fire twice or fire late |
| Smear | the wet output soldered back into the shifter's input | climbing pitch spirals (soft-clipped, bounded) |
| Drift | the shifter's clock drifts | each step lands up to 90 cents off |
| Crush | the DSP's data bus loses its low bits | sample-and-hold and bit reduction on the wet voice |
| Touch Cal | the touch controller's calibration | Stock / Ghost (phantom touches play random keys) / Stuck (a key that will not let go for 4-12 steps) |
| Bend | master | Off = stock |

## Parameters and CPU

66 parameters, order frozen once released (`src/tll_params.h`). CPU on this PC (one instance, 48 kHz, 128-sample
blocks): 0.1-0.3 % of a core in every mode except the two Sine modes (0.9 %, the tracker). The MPC's ARM core is
several times slower: expect a few percent, the Sine modes the most.

## Reskin 2026-12-14 (0.2.0): the pedal in 3D, on a wooden table

Asked for by the owner on 2026-12-14: the house 3D pedal style (Howlz / Junkz / Chirpz), with a beautiful scene behind
the pedal: a warm wooden table (procedural wood in Blender: planks with seams, grain that warps along each plank, a
satin varnish, a pool of light with a soft fall-off). Skin only: no DSP, parameter or Q-Link change
(`skins/Q-Links.json` byte-identical to 0.1.3, checked with `cmp`). Route: handbook `references/pedal-3d-process.md`.

Files: `tools/face_geom.py` (positions, in the reference photo's pixels), `tools/face_paint.py` (the flat print),
`tools/render_pedal.py` (Blender 5.1: the box, the table, the lights; writes `tools/chassis/pedal.png`, `table.png`
and `anchors.json`), `tools/make_skin.py` (live parts over the plate, the deck, the other pages).

* Parts: the four big knobs are turned black domes with the house engraved pointer (`shared/knob_indent_line.py`) and
  their value on the cap; the touch keys and the RANDOM tact light lilac in their own plane; the ENVELOPE tact shows
  four dots (the lit one is the envelope); the three footswitches are clear buttons over the rendered chrome; the five
  lamps are the usual `led_*` strips (lit with `tools/led_glow.py`); the OLED bars are placed from the window's
  projected corners.
* Logo: the Greasy.wtf mark replaces the maker's name at the foot of the face; our record crate stays top left.
* Pages: PEDAL is the plate plus the KNOB PAGES deck (slate panel, frosted cards); SEQ and USER keep their panels on the
  empty table (`table.png`, same camera and light); BENT is the shared circuit-board page and is unchanged.
* The old flat 2D face (0.1.x) is gone; its photo-pixel layout lives on in `face_geom.py`.

