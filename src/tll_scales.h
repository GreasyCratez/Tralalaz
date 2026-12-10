// tll_scales.h - Tralalaz scales, step values, divisions and the other name tables.
//
// SPDX-License-Identifier: MIT
//
// The pedal's manual lists 16 scales by name but counts 27, and its display shows "Ionian UP". Our reading (written in
// docs/DESIGN.md): the 7 church modes and the 4 tonal scales come UP and DOWN (7*2 + 4*2 = 22), the 5 non-tonal scales
// once (27). Each scale is 8 slots, "from bottom to top" as the manual lists them.
//   UP:   slot 1 = the root (0), rising. If the top slot lies above +19 (the user scales' ceiling, "a 5th of the upper
//         octave"), the whole list moves down an octave until it fits.
//   DOWN: slot 1 = the root (0), falling. If the bottom slot lies under -24, the list moves up an octave until it fits.
//   Non-tonal: the list moves down from root = 0 in octaves until its top is at or under +19 (Oct & 5th then spans
//         exactly -24..+19, the user-scale range: the reason we believe this placement).
#pragma once

#include <algorithm>

namespace tll {

constexpr int kNumScales = 30;     // 27 + User 1-3
constexpr int kFirstUser = 27;
constexpr int kNumStepValues = 25; // Rest, Lo1..Lo8, 1..8, Hi1..Hi8

inline const char* const* scaleNames()
{
    static const char* const n[kNumScales] = {
        "Ionian Up", "Ionian Dn", "Dorian Up", "Dorian Dn", "Phrygian Up", "Phrygian Dn", "Lydian Up", "Lydian Dn",
        "Mixolyd Up", "Mixolyd Dn", "Aeolian Up", "Aeolian Dn", "Locrian Up", "Locrian Dn",
        "MajPenta Up", "MajPenta Dn", "MinPenta Up", "MinPenta Dn", "Maj&5th Up", "Maj&5th Dn", "Min&5th Up", "Min&5th Dn",
        "Oct.4th&5th", "Oct.5th&6th", "Oct.5th&7th", "Oct&5th", "4th.5th&9th",
        "User 1", "User 2", "User 3" };
    return n;
}

// the 16 named scales, bottom to top from the root, as the manual lists them
inline const int* baseScale(int b)
{
    static const int s[16][8] = {
        { 0, 2, 4, 5, 7, 9, 11, 12 },     // Ionian
        { 0, 2, 3, 5, 7, 9, 10, 12 },     // Dorian
        { 0, 1, 3, 5, 7, 8, 10, 12 },     // Phrygian
        { 0, 2, 4, 6, 7, 9, 11, 12 },     // Lydian
        { 0, 2, 4, 5, 7, 9, 10, 12 },     // Mixolydian
        { 0, 2, 3, 5, 7, 8, 10, 12 },     // Aeolian
        { 0, 1, 3, 5, 6, 8, 10, 12 },     // Locrian
        { 0, 2, 4, 7, 9, 12, 14, 16 },    // Major Penta: R 9 M3 5 6 R 9 M3
        { 0, 3, 5, 7, 10, 12, 15, 17 },   // Minor Penta: R m3 4 5 7 R m3 4
        { 0, 4, 7, 12, 16, 19, 24, 28 },  // Major & 5th: R M3 5 R M3 5 R M3
        { 0, 3, 7, 12, 15, 19, 24, 27 },  // Minor & 5th
        { 0, 5, 7, 12, 17, 19, 24, 29 },  // Oct, 4th & 5th
        { 0, 7, 9, 12, 19, 21, 24, 31 },  // Oct, 5th & 6th
        { 0, 7, 10, 12, 19, 22, 24, 31 }, // Oct, 5th & 7th (the bluesy minor 7th)
        { 0, 7, 12, 19, 24, 31, 36, 43 }, // Oct & 5th
        { 0, 2, 5, 7, 12, 14, 17, 19 } }; // 4th, 5th & 9th: R 9 4 5 R 9 4 5
    return s[std::clamp(b, 0, 15)];
}

// slot semitones of a built-in scale (0..26)
inline void scaleSlots(int scale, int out[8])
{
    scale = std::clamp(scale, 0, kFirstUser - 1);
    int base, dir;
    if (scale < 22) { base = scale / 2; dir = (scale & 1) ? -1 : 1; }
    else { base = 11 + (scale - 22); dir = 0; }
    const int* b = baseScale(base);
    if (dir >= 0)
    {
        int shift = 0;
        while (b[7] + shift > 19) shift -= 12;
        for (int i = 0; i < 8; ++i) out[i] = b[i] + shift;
    }
    else
    {
        // falling from the root through the same notes (Ionian Dn: C B A G F E D C): each slot is the next note
        // under the one before whose pitch class is in the scale
        bool pc[12] = {};
        for (int i = 0; i < 8; ++i) pc[((b[i] % 12) + 12) % 12] = true;
        int d[8];
        d[0] = 0;
        for (int i = 1; i < 8; ++i)
        {
            int x = d[i - 1] - 1;
            while (!pc[((x % 12) + 12) % 12]) --x;
            d[i] = x;
        }
        int shift = 0;
        while (d[7] + shift < -24) shift += 12;
        for (int i = 0; i < 8; ++i) out[i] = d[i] + shift;
    }
}

// step value: 0 = Rest, 1..8 = Lo1..Lo8 (an octave down), 9..16 = 1..8, 17..24 = Hi1..Hi8 (an octave up)
inline bool stepIsRest(int v) { return v <= 0; }
inline int stepSlot(int v) { return v <= 0 ? 0 : (v - 1) % 8; }
inline int stepOct(int v) { return v <= 8 ? -12 : (v <= 16 ? 0 : 12); }

inline const char* const* stepNames()
{
    static const char* const n[kNumStepValues] = {
        "Rest", "Lo1", "Lo2", "Lo3", "Lo4", "Lo5", "Lo6", "Lo7", "Lo8", "1", "2", "3", "4", "5", "6", "7", "8",
        "Hi1", "Hi2", "Hi3", "Hi4", "Hi5", "Hi6", "Hi7", "Hi8" };
    return n;
}

// fold a shift into the shifter's range, an octave at a time
inline int foldSemis(int st)
{
    while (st > 24) st -= 12;
    while (st < -24) st += 12;
    return st;
}

inline const char* const* modeNames()
{
    static const char* const n[8] = { "Normal", "Sine", "Organ", "Sine Hold", "Hold", "Glitch", "Square", "Toy Box" };
    return n;
}
inline const char* const* sfxNames()
{
    static const char* const n[9] = { "2x", "Once", "Reverse", "Skip", "Pause", "Gallop", "Retrigger", "Freeze", "Mmnt Random" };
    return n;
}
inline const char* const* divNames()
{
    static const char* const n[7] = { "1/4", "1/8", "1/8 Swing", "1/8 Trip", "1/16", "1/16 Swing", "1/16 Trip" };
    return n;
}
inline const char* const* envNames()
{
    static const char* const n[4] = { "Sustain", "Staccato", "Fade Out", "Fade In" };
    return n;
}
// Option's meaning per mode
inline const char* optionName(int mode)
{
    static const char* const n[8] = { "Filter", "Oct Mix", "5th Mix", "Oct Mix", "Root Mix", "Filter", "Root Mix", "Filter" };
    return n[std::clamp(mode, 0, 7)];
}
// Toy Box: the mini effect each step value plays
inline const char* const* toyNames()
{
    static const char* const n[8] = { "Oct Up", "Oct Down", "Ring", "Crush", "Trem", "Reverse", "Sweep", "Stutter" };
    return n;
}

// default user scales: User 1 = Ionian, User 2 = minor blues, User 3 = Hirajoshi (a nod to the pedal's home)
inline int defaultUserNote(int scale, int slot)
{
    static const int u[3][8] = { { 0, 2, 4, 5, 7, 9, 11, 12 }, { 0, 3, 5, 6, 7, 10, 12, 15 }, { 0, 2, 3, 7, 8, 12, 14, 15 } };
    return u[std::clamp(scale, 0, 2)][std::clamp(slot, 0, 7)];
}

}  // namespace tll
