# Tralalaz

Tralalaz is an arpeggiator made of pitch shifts, an insert effect for standalone Akai MPCs in the style of an arpeggiating pitch-shift pedal. Play a note, a chord, a voice or a loop into it: an 8-step sequencer walks it up and down a scale in
time with the MPC, in eight modes from a clean shifter to sine, organ, square, held notes, tape glitches and a toy box
of mini effects. A footswitch of sequence effects (double time, reverse, gallop, freeze...) bends the pattern while
you play, and eight touch keys play any step by hand.

![Tralalaz, PEDAL page](docs/skin-preview/Tralalaz%20-%20PEDAL%20(clean).png)

Not affiliated with or endorsed by the makers of the original hardware.

**Status:** 0.2.0 (2026-12-14): skin only: the pedal is now a 3D object on a wooden table (Blender-rendered plate, real knobs, keys, tact buttons and footswitches), with the Greasy.wtf mark; the sound, parameters and Q-Links are unchanged from 0.1.3. Built and tested offline (validator 0 errors / 0 warnings, host_sim PASS, `skins/Q-Links.json` byte-identical); tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-17. Earlier, 0.1.3 (2026-12-12): picking a preset now moves the on-screen knobs; 0.1.2 (2026-12-10): the status LEDs glow when on and stay dark when off (`tools/led_glow.py`), tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

**Earlier status: 0.1.1, built and tested offline 2026-12-10.** 0.1.0 was installed on an MPC Key 61 (2026-12-10). Not tried on an MPC Sample or a 64-bit MPC.

**Status lamps (0.1.1):** every switch on the PEDAL face has an LED that is dark when off and glows when on: red over
the centre footswitch (Active), white under SEQUENCE FX (Seq FX on), lilac beside CLOCK (lit = following the MPC's
tempo) and RANDOM (lit = random order). The white lamp under TAP is lit when tap tempo is in charge (Clock = Internal);
Tap itself flips on every press, so it has no on state of its own to show.

## Requirements

* An MPC with MPC OS 3.10.1 or later.
* On the MPC, set **Preferences > Enhancements (Beta) > Enable Enhancements** and **External Plugin Support**.

## Install

1. Copy the folder `GreasyCratez - VST - Tralalaz` into the folder `VST2 Plugins` at the root of an MPC drive.
2. Restart the MPC.
3. Add Tralalaz as an insert effect: **External VST Plugins > GreasyCratez > Tralalaz**.

To remove Tralalaz, delete the folder.

## MPC Sample (Knob FX)

Tralalaz also runs on the MPC Sample as a Knob FX. You need firmware 1.4.0 or later. Set **MIDI Config > Dev
Enhancements (Beta) > Custom Plug-In Support**. Install it through the microSD card in SD Card Access mode. The MPC
Sample shows no plugin pages; everything else keeps the loaded program's values.

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Mode | Scale |
| 2 | Divide | Option |
| 3 | Wet | Envelope |

Program 0 on the MPC Sample: engaged, Clock = MPC (it follows the device's tempo), the Init sequence in Ionian Up.

## How to play it

* Put it on a track with a clean, steady source first (a held guitar or synth note, a vocal pad, a sampled chord).
  Every mode but Sine and Sine Hold takes chords.
* **Mode** picks the voice; **Scale** the notes the steps choose from; the **Step 1..8** values pick a slot of the
  scale (1..8) in the middle octave, an octave down (Lo) or up (Hi), or a **Rest**.
* **Divide** and **Steps** set the rhythm: 1/4 to 1/16 triplets, swung eighths and sixteenths, any length from 1 to 8
  (odd lengths make odd meters).
* **Clock = MPC** follows the MPC's tempo and, while it plays, its song position: the sequence starts on step 1 with
  the MPC and stays on the grid. **Internal** runs on the **BPM** knob (60-400) or a **TAP** tempo (tap the footswitch
  in quarter notes; turning BPM takes the tempo back).
* **Envelope** shapes each step: Sustain, Staccato, Fade Out, Fade In.
* **Seq FX** picks what the SEQUENCE FX footswitch does: 2x, Once (stop on the last step), Reverse, Skip, Pause,
  Gallop, Retrigger (back to step 1 on every press), Freeze (hold the step and keep it sounding), Mmnt Random.
* **Touch keys**: touch a dot to play that scale slot at once; the sequence comes back when you let go. If the MPC
  latches the key instead of springing it back, touch it again to release it. The latest key touched wins.
* **Hold** and **Sine Hold** catch the sound (Sine Hold: the note) playing when you engage the pedal, or the next one
  if nothing is playing, and sequence it for as long as the pedal stays on. Engage again to catch a new one.
* **Option** changes with the mode: the tone filter (Normal, Glitch, Toy Box: 64 is flat, left darker, right
  thinner), the 5th's level (Organ), the unshifted root (Hold, Square), the octave below (Sine, Sine Hold).
* **User 1-3** scales are yours to write on the USER page: 8 notes each, from two octaves down to a 5th above. They
  start as a major scale, a minor blues and Hirajoshi.
* **Glide** is ours: a portamento between steps.

## Pages and Q-Links

| Page | What is on it |
|---|---|
| PEDAL | left: the pedal face (its four knobs, the tact buttons, the eight touch keys, the three footswitches); right: the pages each knob steps through on the pedal, as four Q-Link columns: VOLUME (Volume, Dry, Wet, Option), MODE·SCALE·SFX (Mode, Scale, Seq FX, Envelope), BPM·DIV·STEP (BPM, Divide, Steps, Rotate), OURS (Glide, Clock, Random, Seq FX Sw) |
| SEQ | the display blown up: the eight steps as bars. This page's two Q-Link banks run across (steps 1-4, then 5-8), like the pedal's own row of bars and touch keys; every other page runs in columns |
| USER | User 1 and User 2, notes 1-4 and 5-8 of each as four columns; tap USER again for USER 3 (User 3 in two columns) |
| BENT | the bends (below) |

## Look

0.2.0: the pedal as a 3D object, after the real arpeggiator pedal: a slate die-cast box with the white rule round the
face, the black OLED window (its eight step bars are live), four tact buttons, the frosted cloud with the four big black
knobs (an engraved pointer line, the value on the cap) and the eight touch keys, the rounded-square TRALALAZ and three
chrome footswitches in periwinkle rings, lying on a warm wooden table. The Greasy.wtf mark sits at the foot, our record
crate where the maker's banana is. The KNOB PAGES deck beside it carries the Q-Link columns; SEQ and USER sit on the same
table. The BENT page is unchanged.

## BENT (GC-67)

Seven circuit bends on our own board, all off until you turn **Bend** on (with Bend off the sound is bit-identical to
the stock plugin): **Grain** (the shifter splices where it falls and its window breathes: warble, stutter, buzz),
**Slew** (every step swoops in and overshoots), **Jitter** (steps stall, fire twice or late), **Smear** (the wet
output fed back into the shifter: climbing spirals), **Drift** (each step lands a little off pitch), **Crush** (the
wet voice loses bits and rate) and **Touch Cal** (Stock, Ghost: phantom touches play random keys, or Stuck: a key
that will not let go for a few steps).

## Programs

18 programs, level-matched to the dry signal (-4.1 to +1.8 dB): Init, Music Box, Stairwell, Cathedral Ladder,
Pentatonic Rain, Chiptune Arp, Sine Flute, Held Choir, Fifths Machine, Bass Walker, Tape Glitch, Toy Box Parade,
Hirajoshi Steps, Gallop Organ, and four Bent ones (Spiral Stairs, Ghost Fingers, Warped Grains, Broken Toy).

## What works, what does not

* Works (tested on the computer): every interval of every scale lands within about 1 cent on a steady note (a
  correlation-spliced shifter); the Sine modes track 98 Hz to 523 Hz within 3 cents; steps land on time at every
  division (16 steps in 2 s at 120 BPM in 1/16, a swung pair per quarter), on the host's song position at 90 BPM, and
  on a tap tempo (taps 0.4 s apart = 150 BPM); Reverse, Once, Random never repeating a step; Hold and Sine Hold ring
  on after the input stops; bypass passes the input bit for bit; Bend Off is bit-identical in all 8 modes; 25 s of
  random settings at odd block sizes stay finite. The MPC host simulator passes (20 checks).
* Our readings, not the pedal's published numbers: how the 27 scales are laid out (Up / Dn for the church modes and
  the tonal scales), what Option does in Glitch and Toy Box, the eight Glitch speeds and the eight Toy Box effects,
  the Hold loop's length. All in `docs/DESIGN.md`.
* Not implemented: the pedal's 9 preset slots, PATCH/BANK and Quick Change (the MPC's program list does that job);
  MIDI clock, MIDI note control and the expression pedal (the MPC gives effects no MIDI and no expression input:
  Clock = MPC replaces MIDI clock); editing steps with the knob-push gestures (every step is its own control here).
* Momentary footswitches (holding ACTIVE for a momentary bypass) depend on how the MPC springs touch buttons back;
  not checked on hardware. Tap and Retrigger are written to work either way.
* Sine and Sine Hold want one note at a time, as on the pedal.

## CPU

On this PC, one instance at 48 kHz: 0.1-0.3 % of a core in most modes, 0.9 % in Sine and Sine Hold (the pitch
tracker). The MPC's ARM core is several times slower: expect a few percent, the Sine modes the most. Not measured on
hardware.

## Build

```
python tools/build_all.py          DSP tests, native build, skin + previews, arm32 + arm64, host_sim, zip
python tools/build_all.py test     DSP tests only
```

`tools/render_demo.cpp` renders a plucked phrase through the main programs to `build/demo/` for listening on the
computer.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez. Fonts in `tools/fonts/` are under the SIL Open Font License (their licence
files sit next to them).

## Changes

* **0.2.0** (2026-12-14): a new 3D pedal skin on a wooden table (the route of Junkz / Howlz); the sound, parameters and
  Q-Links are unchanged from 0.1.3.
* **0.1.3** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): First release. Tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.
