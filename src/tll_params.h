// tll_params.h - Tralalaz parameter indices. The order is the plugin's identity: once released it never changes
// (append new parameters after the last one). The skin (tools/make_skin.py) reads build/params.json, not this file.
//
// SPDX-License-Identifier: MIT
#pragma once

namespace tlp {

enum Param
{
    // the VOLUME knob's pages
    kVol = 0,      // Volume: master, square law, 100 = unity (parameter 0: the host nudges it on load, harmless)
    kDry,          // Dry: the clean signal
    kWet,          // Wet: the sequenced, shifted signal
    kOpt,          // Option: per mode (tone filter / 5th mix / root mix / octave mix)
    // the MODE/SCALE/SFX knob's pages
    kMode,         // Normal, Sine, Organ, Sine Hold, Hold, Glitch, Square, Toy Box
    kScale,        // 27 scales + User 1-3
    kSfx,          // which sequence effect the SEQUENCE FX footswitch fires
    // the BPM/DIV/STEP knob's pages
    kBpm,          // 60-400 (the internal clock; the MPC's tempo wins while Clock = MPC and the host has one)
    kDiv,          // note division of a step
    kSteps,        // sequence length 1-8
    // the SEQUENCE knob
    kRotate,       // scroll mode: the pattern turned by 0-7 steps
    kStep1, kStep2, kStep3, kStep4, kStep5, kStep6, kStep7, kStep8,   // Rest, Lo1..Lo8, 1..8, Hi1..Hi8
    // the tact buttons
    kClock,        // Internal, MPC
    kRandom,       // random order, never the same step twice
    kEnv,          // Sustain, Staccato, Fade Out, Fade In
    // the footswitches
    kActive,       // engaged (the bypass switch); default On
    kSfxOn,        // the SEQUENCE FX footswitch
    kTap,          // tap tempo: every change of this switch is a tap (works latched or momentary)
    // the eight touch keys
    kKey1, kKey2, kKey3, kKey4, kKey5, kKey6, kKey7, kKey8,
    // the three user scales, 8 notes each, -24..+19 semitones
    kUser = kKey8 + 1,
    kUserLast = kUser + 23,
    // ours
    kGlide,        // portamento between steps (not on the pedal)
    // BENT (GC-67)
    kBGrain,       // the shifter's window cap: long windows warble and stutter, short ones buzz
    kBSlew,        // the step clock's glide cap leaks: every step swoops in and overshoots
    kBJitter,      // a dirty timing cap: steps fire early, late, twice or not at all
    kBSmear,       // the wet output soldered back into the shifter: pitches climb in spirals
    kBDrift,       // the shifter's clock drifts: each step lands a little off pitch
    kBCrush,       // the DSP's data bus loses its low bits
    kBTouch,       // Touch Cal: Stock / Ghost (phantom touches) / Stuck (a key that will not let go)
    kBend,         // BENT master: Off = the stock pedal, bit for bit
    kNumParams
};

static_assert(kUser == 33, "user scales start at 33");
static_assert(kGlide == 57, "glide is 57");
static_assert(kNumParams == 66, "66 parameters");

}  // namespace tlp
