// render_demo.cpp - renders a short plucked phrase through each factory program's engine settings to WAV files, so
// the programs can be heard on the computer. Built and run by tools/render_demo.py; output in build/demo/.
//
// SPDX-License-Identifier: MIT
//
// The programs are repeated here by mode / scale / steps (the plugin's own table lives in src/Tralalaz.cpp).

#include "tll_engine.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

using namespace tll;

static const float kFs = 48000.0f;

static void writeWav(const std::string& path, const std::vector<float>& L, const std::vector<float>& R)
{
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) return;
    const uint32_t n = (uint32_t)L.size(), bytes = n * 4;
    auto u32 = [&](uint32_t v) { std::fwrite(&v, 4, 1, f); };
    auto u16 = [&](uint16_t v) { std::fwrite(&v, 2, 1, f); };
    std::fwrite("RIFF", 1, 4, f); u32(36 + bytes); std::fwrite("WAVEfmt ", 1, 8, f);
    u32(16); u16(1); u16(2); u32((uint32_t)kFs); u32((uint32_t)kFs * 4); u16(4); u16(16);
    std::fwrite("data", 1, 4, f); u32(bytes);
    for (uint32_t i = 0; i < n; ++i)
    {
        const int16_t a = (int16_t)std::lround(std::clamp(L[i], -1.0f, 1.0f) * 32000.0f);
        const int16_t b = (int16_t)std::lround(std::clamp(R[i], -1.0f, 1.0f) * 32000.0f);
        std::fwrite(&a, 2, 1, f); std::fwrite(&b, 2, 1, f);
    }
    std::fclose(f);
}

// a plucked string (Karplus-Strong), a few notes of a slow phrase
static std::vector<float> phrase(float sec)
{
    std::vector<float> x((size_t)(sec * kFs), 0.0f);
    const float notes[] = { 146.83f, 196.0f, 164.81f, 220.0f };
    uint32_t r = 99u;
    for (int k = 0; k < 4; ++k)
    {
        const float hz = notes[k];
        const size_t start = (size_t)(k * sec / 4.0f * kFs);
        const int P = (int)(kFs / hz);
        std::vector<float> d((size_t)P);
        for (auto& v : d) { r = r * 1664525u + 1013904223u; v = ((float)(r >> 8) / 8388608.0f - 1.0f) * 0.5f; }
        int idx = 0;
        for (size_t i = start; i < x.size(); ++i)
        {
            const int j = (idx + 1) % P;
            const float y = 0.4985f * (d[(size_t)idx] + d[(size_t)j]);
            x[i] += d[(size_t)idx];
            d[(size_t)idx] = y;
            idx = j;
        }
    }
    return x;
}

struct Demo { const char* file; int mode, scale, div, steps, env; int step[8]; float dry, wet, opt; bool random; float glide; };

int main(int argc, char** argv)
{
    const std::string out = argc > 1 ? argv[1] : ".";
    const Demo demos[] = {
        { "01 Init", 0, 0, 4, 8, 0, { 9, 11, 13, 16, 13, 11, 10, 12 }, 100, 78, 64, false, 0 },
        { "02 Music Box", 3, 14, 4, 8, 2, { 9, 11, 13, 14, 15, 14, 13, 11 }, 85, 100, 30, false, 0 },
        { "03 Stairwell", 0, 0, 4, 8, 1, { 9, 10, 11, 12, 13, 14, 15, 16 }, 95, 90, 50, false, 0 },
        { "04 Cathedral Ladder", 2, 4, 1, 8, 0, { 9, 13, 16, 13, 17, 13, 16, 11 }, 90, 80, 70, false, 6 },
        { "05 Pentatonic Rain", 0, 16, 4, 8, 2, { 13, 15, 17, 15, 14, 11, 9, 11 }, 95, 90, 40, true, 0 },
        { "06 Chiptune Arp", 6, 18, 6, 6, 1, { 12, 13, 14, 15, 14, 13, 0, 0 }, 70, 85, 20, false, 0 },
        { "07 Sine Flute", 1, 2, 1, 8, 3, { 9, 13, 11, 14, 12, 16, 13, 10 }, 85, 95, 25, false, 12 },
        { "08 Held Choir", 4, 10, 1, 4, 0, { 9, 12, 13, 16, 0, 0, 0, 0 }, 70, 95, 45, false, 10 },
        { "10 Bass Walker", 0, 11, 1, 8, 1, { 1, 3, 5, 8, 9, 8, 5, 3 }, 90, 90, 25, false, 0 },
        { "11 Tape Glitch", 5, 0, 4, 8, 0, { 9, 10, 11, 12, 13, 14, 15, 16 }, 80, 90, 64, false, 0 },
        { "12 Toy Box Parade", 7, 0, 4, 8, 0, { 9, 10, 11, 12, 13, 14, 15, 16 }, 85, 85, 64, false, 0 },
    };
    const std::vector<float> in = phrase(8.0f);
    for (const Demo& d : demos)
    {
        Engine e;
        e.prepare(kFs);
        Settings s;
        s.clockMpc = false; s.bpm = 100; s.mode = d.mode; s.scale = d.scale; s.div = d.div; s.steps = d.steps; s.env = d.env;
        for (int i = 0; i < 8; ++i) s.step[i] = d.step[i];
        s.dry = d.dry; s.wet = d.wet; s.opt = d.opt; s.random = d.random; s.glide = d.glide;
        for (int u = 0; u < 3; ++u) for (int k = 0; k < 8; ++k) s.user[u][k] = defaultUserNote(u, k);
        e.set(s); e.reset();
        std::vector<float> L(in.size()), R(in.size());
        for (size_t i = 0; i < in.size(); i += 128)
            e.process(&in[i], &in[i], &L[i], &R[i], (int)std::min<size_t>(128, in.size() - i));
        writeWav(out + "/" + d.file + ".wav", L, R);
        std::printf("wrote %s.wav\n", d.file);
    }
    writeWav(out + "/00 Dry input.wav", in, in);
    return 0;
}
