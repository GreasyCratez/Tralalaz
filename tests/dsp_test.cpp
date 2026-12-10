// dsp_test.cpp - Tralalaz engine tests: the scales, the step clock, the pitch shifts, every mode, bypass, BENT off
// bit for bit, a parameter fuzz and a CPU figure.
//
// SPDX-License-Identifier: MIT
//
// Built and run by tools/run_tests.py (native, from build/).

#include "tll_engine.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace tll;

static int g_fail = 0;
#define CHECK(cond, ...) do { if (!(cond)) { std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); ++g_fail; } \
                              else { std::printf("ok:   "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float kFs = 48000.0f;

static std::vector<float> tone(float hz, float sec, float amp = 0.4f, int harmonics = 1, float decay = 0.0f)
{
    std::vector<float> x((size_t)(sec * kFs));
    for (size_t i = 0; i < x.size(); ++i)
    {
        const float t = (float)i / kFs;
        float s = 0.0f;
        for (int h = 1; h <= harmonics; ++h) s += std::sin(kTwoPi * hz * h * t) / (float)h;
        x[i] = amp * s * (decay > 0.0f ? std::exp(-t / decay) : 1.0f);
    }
    return x;
}

struct Run { std::vector<float> L, R; std::vector<int> pos; };

static Run run(Engine& e, const std::vector<float>& in, int block = 128, Settings* s = nullptr)
{
    Run r;
    r.L.assign(in.size(), 0.0f); r.R.assign(in.size(), 0.0f);
    for (size_t i = 0; i < in.size(); i += (size_t)block)
    {
        const int n = (int)std::min((size_t)block, in.size() - i);
        if (s) { e.set(*s); }
        e.process(&in[i], &in[i], &r.L[i], &r.R[i], n);
        r.pos.push_back(e.stepPos());
    }
    return r;
}

static float rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0; for (size_t i = a; i < b && i < x.size(); ++i) s += (double)x[i] * x[i];
    return (float)std::sqrt(s / (double)std::max<size_t>(1, b - a));
}
static float peak(const std::vector<float>& x) { float p = 0; for (float v : x) p = std::max(p, std::fabs(v)); return p; }
static bool finite(const std::vector<float>& x) { for (float v : x) if (!std::isfinite(v)) return false; return true; }

// the strongest period in x[a..a+n): normalised autocorrelation, 50 Hz..2 kHz
static float pitchOf(const std::vector<float>& x, size_t a, size_t n)
{
    int best = -1; double bestV = -1;
    const int lo = (int)(kFs / 2000.0f), hi = (int)(kFs / 50.0f);
    std::vector<double> c((size_t)hi + 2, 0.0);
    for (int lag = lo; lag <= hi + 1; ++lag)
    {
        double s = 0, e1 = 0, e2 = 0;
        for (size_t i = a; i < a + n; ++i) { s += (double)x[i] * x[i + (size_t)lag]; e1 += (double)x[i] * x[i]; e2 += (double)x[i + (size_t)lag] * x[i + (size_t)lag]; }
        c[(size_t)lag] = s / std::sqrt(e1 * e2 + 1e-20);
    }
    // the first strong peak (avoids picking an octave below)
    double mx = 0; for (int lag = lo; lag <= hi; ++lag) mx = std::max(mx, c[(size_t)lag]);
    for (int lag = lo + 1; lag <= hi; ++lag)
        if (c[(size_t)lag] > 0.9 * mx && c[(size_t)lag] >= c[(size_t)lag - 1] && c[(size_t)lag] >= c[(size_t)lag + 1]) { best = lag; bestV = c[(size_t)lag]; break; }
    if (best < 0) return 0.0f;
    const double y0 = c[(size_t)best - 1], y1 = bestV, y2 = c[(size_t)best + 1];
    const double d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2);
    return kFs / (float)(best + d);
}
static float cents(float hz, float ref) { return 1200.0f * std::log2(hz / ref); }

static Settings base()
{
    Settings s;
    s.clockMpc = false; s.bpm = 120; s.div = 4; s.steps = 8; s.env = 0; s.dry = 0; s.wet = 100; s.vol = 100;
    for (int i = 0; i < 8; ++i) s.step[i] = 9;
    for (int u = 0; u < 3; ++u) for (int k = 0; k < 8; ++k) s.user[u][k] = defaultUserNote(u, k);
    return s;
}

int main()
{
    // ---- scales ----
    {
        int sl[8];
        scaleSlots(0, sl);
        CHECK(sl[0] == 0 && sl[4] == 7 && sl[7] == 12, "Ionian Up = 0 2 4 5 7 9 11 12 (got %d .. %d .. %d)", sl[0], sl[4], sl[7]);
        scaleSlots(1, sl);
        CHECK(sl[1] == -1 && sl[7] == -12, "Ionian Dn falls C B A G F E D C");
        scaleSlots(25, sl);
        CHECK(sl[0] == -24 && sl[7] == 19, "Oct & 5th spans exactly -24..+19, the user-scale range");
        bool inRange = true;
        for (int sc = 0; sc < kFirstUser; ++sc) { scaleSlots(sc, sl); for (int k = 0; k < 8; ++k) if (sl[k] < -24 || sl[k] > 19) inRange = false; }
        CHECK(inRange, "every built-in scale slot lies in -24..+19");
        CHECK(foldSemis(31) == 19 && foldSemis(-31) == -19, "Hi / Lo shifts fold back into +-24");
    }

    Engine e;
    e.prepare(kFs);

    // ---- step clock: 120 BPM, 1/16 = 8 steps a second ----
    {
        Settings s = base();
        for (int i = 0; i < 8; ++i) s.step[i] = 9 + i;
        e.set(s); e.reset();
        auto in = tone(220, 2.0f);
        Run r = run(e, in, 128, &s);
        int changes = 0;
        for (size_t i = 1; i < r.pos.size(); ++i) if (r.pos[i] != r.pos[i - 1]) ++changes;
        CHECK(changes >= 15 && changes <= 16, "1/16 at 120 BPM: %d step changes in 2 s (16 expected)", changes);
        // swing 1/8: long + short
        s.div = 2; e.set(s); e.reset();
        r = run(e, in, 64, &s);
        changes = 0;
        for (size_t i = 1; i < r.pos.size(); ++i) if (r.pos[i] != r.pos[i - 1]) ++changes;
        CHECK(changes >= 7 && changes <= 8, "1/8 swing at 120 BPM: %d changes in 2 s (8 expected)", changes);
    }

    // ---- pitch: each slot of Ionian Up lands on its interval ----
    {
        const int want[5] = { 0, 4, 7, 12, -12 };
        const int val[5] = { 9, 11, 13, 16, 1 };   // 1, 3, 5, 8, Lo1
        float worst = 0;
        for (int k = 0; k < 5; ++k)
        {
            Settings s = base();
            for (int i = 0; i < 8; ++i) s.step[i] = val[k];
            e.set(s); e.reset();
            auto in = tone(220, 1.0f);
            Run r = run(e, in, 128, &s);
            const float hz = pitchOf(r.L, 24000, 4096);
            const float ref = 220.0f * std::exp2(want[k] / 12.0f);
            const float c = cents(hz, ref);
            worst = std::max(worst, std::fabs(c));
            CHECK(std::fabs(c) < 10.0f, "Normal, step %s: %.1f Hz for %.1f Hz (%+.1f cents)", stepNames()[val[k]], hz, ref, c);
        }
        std::printf("      worst shift error %.1f cents\n", worst);
    }

    // ---- the Sine mode tracks the input and plays the step's pitch ----
    {
        Settings s = base();
        s.mode = 1; s.opt = 0;
        for (int i = 0; i < 8; ++i) s.step[i] = 13;   // +7
        float worst = 0;
        const float notes[4] = { 98.0f, 196.0f, 329.6f, 523.3f };
        for (float f0 : notes)
        {
            e.set(s); e.reset();
            auto in = tone(f0, 1.0f, 0.4f, 4);
            Run r = run(e, in, 128, &s);
            const float hz = pitchOf(r.L, 30000, 4096);
            const float c = cents(hz, f0 * 1.4983f);
            worst = std::max(worst, std::fabs(c));
            CHECK(std::fabs(c) < 15.0f, "Sine mode on %.0f Hz plays a 5th up: %.1f Hz (%+.1f cents)", f0, hz, c);
        }
        std::printf("      tracker + sine worst %.1f cents\n", worst);
    }

    // ---- Hold keeps sounding after the input stops ----
    {
        Settings s = base();
        s.mode = 4; s.opt = 0;
        e.set(s); e.reset();
        std::vector<float> in = tone(196, 0.6f, 0.4f, 4);
        in.resize((size_t)(2.0f * kFs), 0.0f);
        Run r = run(e, in, 128, &s);
        const float late = rms(r.L, (size_t)(1.4f * kFs), (size_t)(1.9f * kFs));
        CHECK(late > 0.03f, "Hold rings on after the input stops (rms %.3f)", late);
        s.mode = 3;   // Sine Hold
        e.set(s); e.reset();
        r = run(e, in, 128, &s);
        const float lateS = rms(r.L, (size_t)(1.4f * kFs), (size_t)(1.9f * kFs));
        CHECK(lateS > 0.03f, "Sine Hold rings on after the input stops (rms %.3f)", lateS);
    }

    // ---- bypass is the input, bit for bit ----
    {
        Settings s = base();
        s.active = false;
        e.set(s); e.reset();
        auto in = tone(330, 0.5f, 0.5f, 3);
        Run r = run(e, in, 100, &s);
        bool same = true;
        for (size_t i = 0; i < in.size(); ++i) if (r.L[i] != in[i] || r.R[i] != in[i]) { same = false; break; }
        CHECK(same, "Active Off passes the input bit for bit");
    }

    // ---- BENT off is the stock pedal bit for bit, in every mode ----
    {
        bool all = true;
        for (int mode = 0; mode < 8; ++mode)
        {
            Settings a = base(), b = base();
            a.mode = b.mode = mode; a.dry = b.dry = 80;
            for (int i = 0; i < 8; ++i) a.step[i] = b.step[i] = 9 + (i * 3) % 16;
            b.bGrain = 90; b.bSlew = 70; b.bJitter = 100; b.bSmear = 120; b.bDrift = 60; b.bCrush = 50; b.bTouch = 2;
            Engine ea, eb;
            ea.prepare(kFs); eb.prepare(kFs);
            ea.set(a); ea.reset(); eb.set(b); eb.reset();
            auto in = tone(147, 1.5f, 0.4f, 5, 0.8f);
            Run ra = run(ea, in, 128, &a), rb = run(eb, in, 128, &b);
            for (size_t i = 0; i < in.size(); ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) { all = false; break; }
        }
        CHECK(all, "Bend Off with every bend turned up = the stock sound, bit for bit, all 8 modes");
    }

    // ---- every mode, every envelope, every Seq FX: finite, under full scale, not silent ----
    {
        bool ok = true;
        float worstPeak = 0;
        for (int mode = 0; mode < 8; ++mode)
            for (int env = 0; env < 4; ++env)
            {
                Settings s = base();
                s.mode = mode; s.env = env; s.dry = 70; s.sfxOn = true; s.sfx = (mode + env) % 9; s.opt = 90;
                for (int i = 0; i < 8; ++i) s.step[i] = 1 + (i * 5) % 24;
                e.set(s); e.reset();
                auto in = tone(110, 1.5f, 0.5f, 6, 0.7f);
                Run r = run(e, in, 128, &s);
                const float p = std::max(peak(r.L), peak(r.R));
                worstPeak = std::max(worstPeak, p);
                if (!finite(r.L) || p > 1.2f || rms(r.L, 0, r.L.size()) < 1e-3f)
                {
                    ok = false;
                    std::printf("      mode %d env %d: peak %.2f rms %.4f\n", mode, env, p, rms(r.L, 0, r.L.size()));
                }
            }
        CHECK(ok, "8 modes x 4 envelopes x Seq FX: finite, peak <= 1.2 (worst %.2f), never silent", worstPeak);
    }

    // ---- Seq FX ----
    {
        Settings s = base();
        s.sfxOn = true; s.sfx = 2;   // Reverse
        e.set(s); e.reset();
        auto in = tone(220, 1.0f);
        Run r = run(e, in, 64, &s);
        int down = 0, up = 0;
        for (size_t i = 1; i < r.pos.size(); ++i)
            if (r.pos[i] != r.pos[i - 1]) { if ((r.pos[i] - r.pos[i - 1] + 8) % 8 == 7) ++down; else ++up; }
        CHECK(down >= 6 && up <= 1, "Reverse walks backwards (%d back, %d other)", down, up);
        s.sfx = 8; s.sfxOn = true;   // Mmnt Random
        e.set(s); e.reset();
        r = run(e, in, 64, &s);
        int repeats = 0, moves = 0;
        int prevStep = -1;
        for (size_t i = 0; i < r.pos.size(); ++i)
        {
            if (i > 0 && r.pos[i] != r.pos[i - 1]) ++moves;
            (void)prevStep;
        }
        // random never repeats a step: every tick is a change
        repeats = 8 - moves;
        CHECK(moves >= 7, "Random moves on every tick (%d moves in 1 s, %d repeats)", moves, repeats < 0 ? 0 : repeats);
        s.sfx = 1;   // Once
        e.set(s); e.reset();
        r = run(e, in, 64, &s);
        CHECK(r.pos.back() == 7, "Once stops on the last step (ends on step %d)", r.pos.back() + 1);
    }

    // ---- the MPC's tempo and song position ----
    {
        Settings s = base();
        s.clockMpc = true; s.hostBpm = 90.0; s.div = 4;
        e.set(s); e.reset();
        auto in = tone(220, 2.0f);
        std::vector<float> oL(in.size()), oR(in.size());
        int changes = 0, last = -2;
        double ppq = 0.0;
        for (size_t i = 0; i < in.size(); i += 128)
        {
            s.hostPpq = ppq;
            e.set(s);
            const int n = (int)std::min<size_t>(128, in.size() - i);
            e.process(&in[i], &in[i], &oL[i], &oR[i], n);
            ppq += 90.0 / 60.0 * n / kFs;
            if (e.stepPos() != last) { ++changes; last = e.stepPos(); }
        }
        // 90 BPM, 1/16: 6 steps a second -> 12 in 2 s (+1 for the first)
        CHECK(changes >= 12 && changes <= 13, "Clock MPC follows the host: %d steps in 2 s at 90 BPM (12 expected)", changes);
        CHECK(std::fabs(e.bpmNow() - 90.0f) < 0.01f, "tempo = the host's (%.2f)", e.bpmNow());
    }

    // ---- tap tempo ----
    {
        Settings s = base();
        e.set(s); e.reset();
        auto in = tone(220, 0.1f);
        std::vector<float> oL(in.size()), oR(in.size());
        // taps every 0.4 s = 150 BPM
        for (int t = 0; t < 4; ++t)
        {
            s.tapCount = t + 1;
            e.set(s);
            for (int b = 0; b < (int)(0.4f * kFs) / 128; ++b) e.process(&in[0], &in[0], &oL[0], &oR[0], 128);
        }
        CHECK(std::fabs(e.bpmNow() - 150.0f) < 3.0f, "tap every 0.4 s = %.1f BPM (150 expected)", e.bpmNow());
    }

    // ---- a touch key plays its slot at once (Ionian slot 5 = +7) and hands back on release ----
    {
        Settings s = base();
        for (int i = 0; i < 8; ++i) s.step[i] = 9;   // the sequence plays the root
        s.env = 1;                                    // Staccato: a held key must still sound all the time
        e.set(s); e.reset();
        auto in = tone(220, 1.0f);
        std::vector<float> oL(in.size()), oR(in.size());
        for (size_t i = 0; i < in.size(); i += 128)
        {
            s.key = (i >= (size_t)(0.25f * kFs) && i < (size_t)(0.75f * kFs)) ? 4 : -1;
            e.set(s);
            e.process(&in[i], &in[i], &oL[i], &oR[i], (int)std::min<size_t>(128, in.size() - i));
        }
        const float held = pitchOf(oL, (size_t)(0.45f * kFs), 4096);
        const float after = pitchOf(oL, (size_t)(0.85f * kFs), 2048);
        const float gateHeld = rms(oL, (size_t)(0.4f * kFs), (size_t)(0.7f * kFs));
        CHECK(std::fabs(cents(held, 220.0f * 1.4983f)) < 10.0f, "Key 5 held plays a 5th up (%.1f Hz)", held);
        CHECK(gateHeld > 0.2f, "a held key sounds through a Staccato envelope (rms %.2f)", gateHeld);
        CHECK(std::fabs(cents(after, 220.0f)) < 10.0f, "released: the sequence's root again (%.1f Hz)", after);
    }

    // ---- fuzz: random settings every block, odd block sizes ----
    {
        uint32_t r = 777u;
        auto rnd = [&]() { r = r * 1664525u + 1013904223u; return (r >> 8) * (1.0f / 16777216.0f); };
        Engine f; f.prepare(44100.0f);
        auto in = tone(165, 25.0f, 0.6f, 6, 0.0f);
        std::vector<float> oL(in.size()), oR(in.size());
        bool ok = true;
        float pk = 0;
        Settings s = base();
        for (size_t i = 0; i < in.size(); )
        {
            const int n = 1 + (int)(rnd() * 511.0f);
            const int m = (int)std::min<size_t>((size_t)n, in.size() - i);
            if (rnd() < 0.3f)
            {
                s.mode = (int)(rnd() * 8); s.scale = (int)(rnd() * 30); s.sfx = (int)(rnd() * 9); s.div = (int)(rnd() * 7);
                s.steps = 1 + (int)(rnd() * 8); s.rotate = (int)(rnd() * 8); s.env = (int)(rnd() * 4);
                s.bpm = 60 + rnd() * 340; s.opt = rnd() * 127; s.dry = rnd() * 127; s.wet = rnd() * 127; s.vol = rnd() * 127;
                for (int k = 0; k < 8; ++k) s.step[k] = (int)(rnd() * 25);
                s.random = rnd() < 0.3f; s.sfxOn = rnd() < 0.5f; s.active = rnd() < 0.9f; s.glide = rnd() * 127;
                s.key = rnd() < 0.2f ? (int)(rnd() * 8) : -1;
                if (rnd() < 0.2f) ++s.tapCount;
                if (rnd() < 0.1f) ++s.sfxPress;
                s.bend = rnd() < 0.5f; s.bGrain = rnd() * 127; s.bSlew = rnd() * 127; s.bJitter = rnd() * 127;
                s.bSmear = rnd() * 127; s.bDrift = rnd() * 127; s.bCrush = rnd() * 127; s.bTouch = (int)(rnd() * 3);
                s.clockMpc = rnd() < 0.5f; s.hostBpm = rnd() < 0.5f ? 60 + rnd() * 120 : 0.0; s.hostPpq = rnd() < 0.5f ? rnd() * 100 : -1;
            }
            f.set(s);
            f.process(&in[i], &in[i], &oL[i], &oR[i], m);
            for (int k = 0; k < m; ++k) { if (!std::isfinite(oL[i + k])) ok = false; pk = std::max(pk, std::fabs(oL[i + k])); }
            i += (size_t)m;
        }
        CHECK(ok && pk < 4.0f, "25 s of random settings, odd blocks, 44.1 kHz: finite, peak %.2f", pk);
    }

    // ---- CPU (this PC; the MPC is several times slower) ----
    {
        auto in = tone(196, 10.0f, 0.4f, 4);
        std::vector<float> oL(in.size()), oR(in.size());
        const char* names[8] = { "Normal", "Sine", "Organ", "Sine Hold", "Hold", "Glitch", "Square", "Toy Box" };
        for (int mode = 0; mode < 8; ++mode)
        {
            Settings s = base(); s.mode = mode; s.dry = 80;
            Engine c; c.prepare(kFs); c.set(s); c.reset();
            const auto t0 = std::chrono::steady_clock::now();
            for (size_t i = 0; i < in.size(); i += 128) c.process(&in[i], &in[i], &oL[i], &oR[i], (int)std::min<size_t>(128, in.size() - i));
            const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::printf("      CPU %-9s %.2f %% of one core (PC)\n", names[mode], sec / 10.0 * 100.0);
        }
    }

    std::printf(g_fail ? "\n%d FAILED\n" : "\nall passed\n", g_fail);
    return g_fail ? 1 : 0;
}
