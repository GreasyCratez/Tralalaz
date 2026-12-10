// tll_engine.h - Tralalaz DSP: an 8-step sequencer of pitch shifts, in the style of the TARARIRA arpeggiator pedal.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (mono inside, like the pedal; the dry path stays stereo):
//
//   in L+R -> mono x --+--------------------------------------------------------------------> DRY  (stereo, untouched)
//                      |
//                      +-> MODE: Normal   shifter(x)                         -> tone filter (Option)
//                      |         Organ    shifter(x) + Option x shifter(x, +5th)
//                      |         Sine     pitch tracker -> sine at the step's pitch (+ Option x octave below)
//                      |         SineHold the same, from the note held when the pedal was engaged
//                      |         Hold     a loop of the sound held at engage -> shifter (+ Option x the loop itself)
//                      |         Glitch   the last step's worth of input replayed at the step's speed / direction
//                      |         Square   x squared up (fuzz) -> shifter (+ Option x the unshifted square)
//                      |         Toy Box  each step fires one of 8 mini effects
//                      v
//                   x STEP ENVELOPE (Sustain / Staccato / Fade Out / Fade In, Rest = silent) ------------> WET
//
//   SEQUENCER: a quarter-note clock (BPM knob, tap, or the MPC's tempo and song position) cut by DIVIDE into steps;
//   each step plays one slot of the SCALE (Lo / mid / Hi octave), STEPS long, turned by ROTATE, in order or RANDOM,
//   bent by the SEQUENCE FX footswitch; a touch key overrides it while held.
//
//   out = Volume x (Dry x in + Wet x wet), and the bypass switch crossfades to the input (bit-exact when off).
//
// Realtime: nothing here allocates, locks or does I/O after the constructor. prepare() only computes coefficients.
// CPU: one shifter (two in Organ), a YIN tracker only in the two Sine modes, spread over every sample.
#pragma once

#include "tll_scales.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace tll {

constexpr float kPi = 3.14159265358979f;
constexpr float kTwoPi = 6.28318530717959f;
constexpr double kMaxFs = 96000.0;   // buffers are sized for this; higher rates still run (shorter times)

inline float levelGain(float v) { const float g = std::max(0.0f, v) / 100.0f; return g * g; }   // 100 = unity
inline float glideSec(float v) { const float u = std::clamp(v / 127.0f, 0.0f, 1.0f); return 0.6f * u * u; }

// small, fast, deterministic random numbers (one per purpose, so bends never change the stock sequence)
struct Rng
{
    uint32_t s = 0x1234567u;
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }   // 0..1
    int below(int n) { return n > 0 ? (int)(next() % (uint32_t)n) : 0; }
};

// lookup tables shared by every instance
struct Tables
{
    static constexpr int kN = 2048;
    float sine[kN + 1];
    float hann[kN + 1];
    Tables()
    {
        for (int i = 0; i <= kN; ++i)
        {
            sine[i] = std::sin(kTwoPi * (float)i / (float)kN);
            hann[i] = 0.5f - 0.5f * std::cos(kTwoPi * (float)i / (float)kN);
        }
    }
    static const Tables& get() { static const Tables t; return t; }
    static float look(const float* t, float ph01)
    {
        const float x = ph01 * (float)kN;
        int i = (int)x;
        if (i < 0) i = 0;
        if (i >= kN) i = kN - 1;
        const float f = x - (float)i;
        return t[i] + (t[i + 1] - t[i]) * f;
    }
};

// ---- the pitch shifter: a delay-line tap that reads at the shifted speed; when it runs out of line it splices
// to a new tap, chosen by a short correlation search so the two line up (periodic input splices a whole number of
// periods apart: no phase slip, the pitch lands exactly). Polyphonic: a chord splices where it matches best. --------
class Shifter
{
public:
    static constexpr int kSize = 16384;   // 170 ms at 96 kHz
    static constexpr int kCorr = 96;      // correlation length, samples (searched every 2nd sample, then refined)
    void prepare(float fs)
    {
        fs_ = fs;
        xfLen_ = std::max(32, (int)(0.010f * fs));
        span_ = std::min(kSize / 4, (int)(0.0135f * fs));   // one period of ~75 Hz
        setWindowMs(36.0f);
        reset();
    }
    void reset()
    {
        std::memset(buf_, 0, sizeof buf_);
        w_ = 0; d1_ = hi_ * 0.5f; xf_ = -1;
    }
    void setWindowMs(float ms)
    {
        hi_ = std::clamp(ms * 0.001f * fs_, (float)(span_ + xfLen_ + 64), (float)kSize - 2.0f * kCorr - 8.0f);
    }
    inline float process(float x, float ratio)
    {
        buf_[w_] = x;
        const float adv = ratio - 1.0f;            // the delay shrinks by this much each sample
        const float lo = 4.0f;
        float y;
        if (xf_ >= 0)
        {
            const float t = (float)xf_ / (float)xfLen_;
            const float g = Tables::look(Tables::get().hann, 0.5f * t);   // 0 -> 1, raised cosine
            y = tap(d1_) * (1.0f - g) + tap(d2_) * g;
            d1_ -= adv; d2_ -= adv;
            d1_ = std::clamp(d1_, 1.0f, (float)kSize - 4.0f);
            if (++xf_ >= xfLen_) { d1_ = d2_; xf_ = -1; }
        }
        else
        {
            y = tap(d1_);
            d1_ -= adv;
            const float need = std::fabs(adv) * (float)xfLen_ + 2.0f;
            if ((adv > 0.0f && d1_ < lo + need) || (adv < 0.0f && d1_ > hi_ - need) || d1_ > hi_ + 1.0f)
                splice(adv);
            d1_ = std::clamp(d1_, 1.0f, (float)kSize - 4.0f);
        }
        w_ = (w_ + 1) & (kSize - 1);
        return y;
    }

private:
public:
    // BENT Grain: splices land where they fall (no search) and fade faster: warble, stutter, buzz. 0 = stock.
    void setGrain(float g01) { grain_ = std::clamp(g01, 0.0f, 1.0f); }

private:
    void splice(float adv)
    {
        if (grain_ > 0.0f)
        {
            rng_ = rng_ * 1664525u + 1013904223u;
            const float u = (float)(rng_ >> 8) * (1.0f / 16777216.0f);
            if (u < grain_)
            {
                const int c0r = adv > 0.0f ? (int)hi_ - span_ : 4 + (int)(std::fabs(adv) * (float)xfLen_) + 2;
                rng_ = rng_ * 1664525u + 1013904223u;
                d2_ = (float)(c0r + (int)((rng_ >> 8) % (uint32_t)std::max(1, span_))) + (d1_ - std::floor(d1_));
                xf_ = (int)((float)xfLen_ * 0.85f * grain_);   // a shorter fade: starts part-way in
                return;
            }
        }
        // candidates: rising pitch wants a long delay again, falling pitch a short one
        const int span = span_;
        const int c0 = adv > 0.0f ? (int)hi_ - span : 4 + (int)(std::fabs(adv) * (float)xfLen_) + 2;
        const int ref = (int)d1_;
        float best = -2.0f; int bestD = c0 + span / 2;
        for (int pass = 0; pass < 2; ++pass)
        {
            const int from = pass == 0 ? c0 : std::max(c0, bestD - 2);
            const int to = pass == 0 ? c0 + span : std::min(c0 + span, bestD + 2);
            const int step = pass == 0 ? 2 : 1;
            const int cstep = pass == 0 ? 2 : 1;
            for (int d = from; d <= to; d += step)
            {
                float sab = 0.0f, sbb = 0.0f, saa = 0.0f;
                for (int j = 0; j < kCorr; j += cstep)
                {
                    const float a = buf_[(w_ - ref - j) & (kSize - 1)];
                    const float b = buf_[(w_ - d - j) & (kSize - 1)];
                    sab += a * b; sbb += b * b; saa += a * a;
                }
                const float c = sab / std::sqrt(saa * sbb + 1e-12f);
                if (c > best) { best = c; bestD = d; }
            }
        }
        d2_ = (float)bestD + (d1_ - (float)ref);   // keep the fractional part: the taps stay in step
        xf_ = 0;
    }
    inline float tap(float d) const
    {
        const float rp = (float)w_ - d + (float)kSize;
        int i = (int)rp;
        const float f = rp - (float)i;
        const float a = buf_[i & (kSize - 1)], b = buf_[(i + 1) & (kSize - 1)];
        return a + (b - a) * f;
    }
    float buf_[kSize] = {};
    int w_ = 0, xf_ = -1, xfLen_ = 480, span_ = 640;
    float d1_ = 800.0f, d2_ = 800.0f, hi_ = 1700.0f, fs_ = 48000.0f, grain_ = 0.0f;
    uint32_t rng_ = 0x2545f491u;
};

// ---- one-pole filters ------------------------------------------------------------------------------------------
struct OnePole
{
    float a = 0.0f, z = 0.0f;
    void setHz(float hz, float fs) { a = 1.0f - std::exp(-kTwoPi * std::clamp(hz, 5.0f, 0.45f * fs) / fs); }
    inline float lp(float x) { z += a * (x - z); return z; }
    inline float hp(float x) { z += a * (x - z); return x - z; }
};

// a 2nd-order low-pass (biquad, RBJ), for the tracker's decimator
struct Biquad
{
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void lowpass(float hz, float q, float fs)
    {
        const float w = kTwoPi * std::clamp(hz, 10.0f, 0.45f * fs) / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q);
        const float n = 1.0f / (1.0f + al);
        b0 = (1.0f - c) * 0.5f * n; b1 = (1.0f - c) * n; b2 = b0; a1 = -2.0f * c * n; a2 = (1.0f - al) * n;
    }
    inline float tick(float x)
    {
        const float y = b0 * x + z1;
        z1 = b1 * x - a1 * y + z2;
        z2 = b2 * x - a2 * y;
        return y;
    }
    void reset() { z1 = z2 = 0.0f; }
};

// ---- the pitch tracker (Sine modes only): YIN on the input decimated to ~12 kHz, one analysis every ~10 ms,
// its lags spread over the samples of the next hop so no block does the whole search -----------------------------
class Tracker
{
public:
    static constexpr int kW = 256, kTauMin = 12, kTauMax = 300, kHop = 128, kRing = 1024;
    void prepare(float fs)
    {
        dec_ = std::max(1, (int)std::lround(fs / 12000.0f));
        fsd_ = fs / (float)dec_;
        aa1_.lowpass(std::min(2400.0f, 0.2f * fsd_ * 2.0f), 0.54f, fs);
        aa2_.lowpass(std::min(2400.0f, 0.2f * fsd_ * 2.0f), 1.31f, fs);
        reset();
    }
    void reset()
    {
        aa1_.reset(); aa2_.reset();
        std::memset(ring_, 0, sizeof ring_);
        wr_ = 0; phase_ = 0; hopCount_ = 0; tau_ = kTauMax + 1; hz = 0.0f; conf = 0.0f; level = 0.0f; fresh = false;
    }
    // feed one input sample
    inline void push(float x)
    {
        const float y = aa2_.tick(aa1_.tick(x));
        if (++phase_ < dec_) return;
        phase_ = 0;
        ring_[wr_] = y;
        wr_ = (wr_ + 1) & (kRing - 1);
        // the running search: a few lags per decimated sample
        if (tau_ <= kTauMax)
        {
            for (int k = 0; k < 3 && tau_ <= kTauMax; ++k, ++tau_)
            {
                float s = 0.0f;
                const float* a = frame_;
                const float* b = frame_ + tau_;
                for (int j = 0; j < kW; ++j) { const float d = a[j] - b[j]; s += d * d; }
                diff_[tau_] = s;
            }
            if (tau_ > kTauMax) finish();
        }
        if (++hopCount_ >= kHop)
        {
            hopCount_ = 0;
            // snapshot the newest kW + kTauMax samples, oldest first, and start a new search
            const int n = kW + kTauMax;
            double e = 0.0;
            for (int i = 0; i < n; ++i)
            {
                frame_[i] = ring_[(wr_ - n + i + kRing * 2) & (kRing - 1)];
                if (i >= n - kW) e += (double)frame_[i] * frame_[i];
            }
            frameLevel_ = (float)std::sqrt(e / kW);
            tau_ = kTauMin;
        }
    }

    float hz = 0.0f;      // the last confident pitch (held through silence)
    float conf = 0.0f;    // 0..1, 1 = a clean periodic note
    float level = 0.0f;   // RMS of the last analysed frame
    bool fresh = false;   // a new confident pitch since the caller last cleared it

private:
    void finish()
    {
        level = frameLevel_;
        // cumulative mean normalised difference
        float run = 0.0f;
        int best = -1;
        float bestV = 1e9f;
        for (int t = kTauMin; t <= kTauMax; ++t)
        {
            run += diff_[t];
            cm_[t] = run > 1e-12f ? diff_[t] * (float)(t - kTauMin + 1) / run : 1.0f;
        }
        for (int t = kTauMin + 1; t < kTauMax; ++t)
        {
            if (cm_[t] < 0.15f && cm_[t] <= cm_[t - 1] && cm_[t] <= cm_[t + 1]) { best = t; bestV = cm_[t]; break; }
            if (cm_[t] < bestV) { bestV = cm_[t]; best = t; }
        }
        if (best <= kTauMin || best >= kTauMax || bestV > 0.35f || level < 1e-4f) { conf = 0.0f; return; }
        // parabolic interpolation around the dip
        const float a = cm_[best - 1], b = cm_[best], c = cm_[best + 1];
        const float den = a - 2.0f * b + c;
        const float off = std::fabs(den) > 1e-9f ? std::clamp(0.5f * (a - c) / den, -0.5f, 0.5f) : 0.0f;
        const float f = fsd_ / ((float)best + off);
        conf = std::clamp(1.0f - bestV * 2.5f, 0.0f, 1.0f);
        // a small change glides, a new note jumps
        if (hz > 0.0f && std::fabs(std::log2(f / hz)) < 0.06f) hz += 0.5f * (f - hz);
        else hz = f;
        fresh = true;
    }

    Biquad aa1_, aa2_;
    float ring_[kRing] = {};
    float frame_[kW + kTauMax + 1] = {};
    float diff_[kTauMax + 2] = {};
    float cm_[kTauMax + 2] = {};
    float frameLevel_ = 0.0f, fsd_ = 12000.0f;
    int dec_ = 4, phase_ = 0, wr_ = 0, hopCount_ = 0, tau_ = kTauMax + 1;
};

// ---- everything the plugin hands the engine each block -----------------------------------------------------------
struct Settings
{
    float vol = 100, dry = 100, wet = 100, opt = 64;
    int mode = 0, scale = 0, sfx = 0, div = 1, steps = 8, rotate = 0;
    float bpm = 120;
    int step[8] = { 9, 11, 13, 16, 13, 11, 10, 12 };
    bool clockMpc = true, random = false;
    int env = 0;
    bool active = true, sfxOn = false;
    int tapCount = 0;          // increments on every tap
    int sfxPress = 0;          // increments on every change of the SEQUENCE FX switch (Retrigger)
    int key = -1;              // the touch key held (0..7), -1 = none
    int user[3][8] = {};
    float glide = 0;
    // host
    double hostBpm = 0.0;      // > 0 when the host gives a tempo
    double hostPpq = -1.0;     // >= 0 when the host is playing and gives a song position
    // BENT
    bool bend = false;
    float bGrain = 0, bSlew = 0, bJitter = 0, bSmear = 0, bDrift = 0, bCrush = 0;
    int bTouch = 0;
};

class Engine
{
public:
    static constexpr int kCtl = 32;   // control-rate period, samples

    Engine()
    {
        ring_.assign((size_t)(kMaxFs * 2.0) + 16, 0.0f);   // 2 s of input for Glitch, Hold and Toy Box
        hold_.assign((size_t)(kMaxFs * 0.6) + 16, 0.0f);
        (void)Tables::get();
    }

    void prepare(float fs)
    {
        fs_ = std::max(8000.0f, fs);
        sh1_.prepare(fs_); sh2_.prepare(fs_);
        trk_.prepare(fs_);
        slewK_ = 1.0f - std::exp(-1.0f / (0.0025f * fs_));        // 2.5 ms gate slew: no clicks
        actK_ = 1.0f - std::exp(-1.0f / (0.008f * fs_));          // 8 ms bypass crossfade
        folA_ = 1.0f - std::exp(-1.0f / (0.002f * fs_));
        folR_ = 1.0f - std::exp(-1.0f / (0.060f * fs_));
        sqPre_.setHz(1400.0f, fs_);
        sqPost_.setHz(5200.0f, fs_);
        reset();
    }

    void reset()
    {
        sh1_.reset(); sh2_.reset(); trk_.reset();
        std::fill(ring_.begin(), ring_.end(), 0.0f);
        std::fill(hold_.begin(), hold_.end(), 0.0f);
        rw_ = 0;
        qpos_ = 0.0; lastIdx_ = -1; tickStart_ = 0.0; tickLen_ = 0.5; pos_ = -1; stepSamples_ = 0; sinceTick_ = 0;
        gate_ = 0.0f; semis_ = 0.0f; semisV_ = 0.0f; ratio_ = 1.0f; act_ = cur_.active ? 1.0f : 0.0f;
        lastActive_ = !cur_.active;   // so an engaged start arms Hold / Sine Hold
        lastMode_ = -1;
        tapAge_ = 1 << 30; nTaps_ = 0; tapBpm_ = 0.0f; lastTapCount_ = cur_.tapCount; lastSfxPress_ = cur_.sfxPress;
        lastBpmKnob_ = cur_.bpm;
        fol_ = 0.0f; sinePh_ = 0.0f; subPh_ = 0.0f;
        holdState_ = 0; holdLen_ = 0; holdPos_ = 0; holdCount_ = 0; heldHz_ = 0.0f; heldAmp_ = 0.0f;
        segStart_ = 0; segLen_ = 1; segT_ = 0.0f;
        toneLp_.z = toneHp_.z = 0.0f; sqPre_.z = sqPost_.z = 0.0f; sweep_.z = 0.0f; ringPh_ = 0.0f; tremPh_ = 0.0f;
        crushHold_ = 0.0f; crushCnt_ = 0; bCrushHold_ = 0.0f; bCrushCnt_ = 0; armedFol_ = 0.0f; keyState_ = -1; held_ = -1;
        lastWet_ = 0.0f; ghostKey_ = -1; ghostLeft_ = 0; driftCents_ = 0.0f; pendingAdvance_ = -1;
        wasPlaying_ = false;
        ctl_ = 0;
    }

    void set(const Settings& s) { cur_ = s; }

    // read-outs for tests
    int stepPos() const { return pos_; }
    float currentSemis() const { return semis_; }
    float trackerHz() const { return trk_.hz; }
    float bpmNow() const { return bpm_; }
    float gate() const { return gate_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const Settings& s = cur_;
        blockSetup(s);
        const Tables& T = Tables::get();
        const float dryG = levelGain(s.dry), wetG = levelGain(s.wet), volG = levelGain(s.vol);
        const float opt01 = std::clamp(s.opt / 127.0f, 0.0f, 1.0f);
        const int mode = std::clamp(s.mode, 0, 7);
        const bool bend = s.bend;
        const double qps = (double)bpm_ / 60.0 / (double)fs_;
        const int ringN = (int)ring_.size();

        for (int i = 0; i < n; ++i)
        {
            const float L = inL[i], R = inR[i];
            const float x = 0.5f * (L + R);
            ring_[(size_t)rw_] = x;
            const int writeAt = rw_;
            rw_ = rw_ + 1 >= ringN ? 0 : rw_ + 1;

            // input follower (Sine amplitude, Hold arming)
            const float ax = std::fabs(x);
            fol_ += (ax > fol_ ? folA_ : folR_) * (ax - fol_);

            // ---- the clock ----
            qpos_ += qps;
            ++sinceTick_;
            const long idx = gridIndex(qpos_);
            if (idx != lastIdx_)
            {
                lastIdx_ = idx;
                gridTick(s, writeAt);
            }
            if (pendingAdvance_ >= 0 && --pendingAdvance_ < 0) advance(s, writeAt, false);
            if (++ctl_ >= kCtl) { ctl_ = 0; control(s); }

            // ---- step envelope ----
            float ph = (float)((qpos_ - tickStart_) / tickLen_);
            ph = std::clamp(ph, 0.0f, 1.0f);
            float target;
            if (rest_) target = 0.0f;
            else if (frozen_ || held_ >= 0) target = 1.0f;
            else switch (s.env)
            {
                case 1: target = ph < 0.45f ? 1.0f : 0.0f; break;            // Staccato
                case 2: target = (1.0f - ph) * (1.0f - ph * 0.35f); break;   // Fade Out
                case 3: target = ph < 0.97f ? ph : 0.0f; break;              // Fade In (cut just before the next)
                default: target = 1.0f; break;                               // Sustain
            }
            gate_ += slewK_ * (target - gate_);

            // ---- the wet voice ----
            float y = 0.0f;
            switch (mode)
            {
                case 0:   // Normal
                {
                    y = sh1_.process(shiftIn(x, bend, s), ratio_);
                    y = tone(y, opt01);
                    break;
                }
                case 2:   // Organ: + a 5th above
                {
                    const float in = shiftIn(x, bend, s);
                    y = (sh1_.process(in, ratio_) + opt01 * sh2_.process(in, ratio_ * 1.49830708f)) / (1.0f + 0.45f * opt01);
                    break;
                }
                case 1: case 3:   // Sine, Sine Hold
                {
                    trk_.push(x);
                    float hz = trk_.hz, amp = fol_ * 1.15f;
                    if (mode == 3)
                    {
                        armSineHold();
                        if (holdState_ == 2) { hz = heldHz_; amp = heldAmp_; }
                    }
                    if (hz <= 0.0f) amp = 0.0f;
                    const float f = std::clamp(hz * ratio_, 10.0f, 0.45f * fs_);
                    sinePh_ += f / fs_; sinePh_ -= std::floor(sinePh_);
                    subPh_ += 0.5f * f / fs_; subPh_ -= std::floor(subPh_);
                    y = amp * (Tables::look(T.sine, sinePh_) + opt01 * 0.8f * Tables::look(T.sine, subPh_)) / (1.0f + 0.3f * opt01);
                    break;
                }
                case 4:   // Hold: the loop held at engage, shifted
                {
                    const float src = holdSample(x);
                    y = sh1_.process(shiftIn(src, bend, s), ratio_) + opt01 * src;
                    y /= (1.0f + 0.5f * opt01);
                    break;
                }
                case 5:   // Glitch
                {
                    y = glitchSample(glitchSpeed_, glitchStutter_);
                    y = tone(y, opt01);
                    break;
                }
                case 6:   // Square: fuzz up the input, then shift it
                {
                    const float pre = sqPre_.lp(x);
                    const float env = std::max(fol_, 1e-4f);
                    const float sq = std::tanh(pre * 24.0f / env) * fol_ * 0.8f;
                    float sh = sh1_.process(shiftIn(sq, bend, s), ratio_);
                    y = sqPost_.lp(sh + opt01 * sq) / (1.0f + 0.4f * opt01);
                    break;
                }
                default:  // Toy Box
                {
                    y = toySample(x, writeAt, ph, bend, s);
                    y = tone(y, opt01);
                    break;
                }
            }
            if (bend) y = bendOut(y, s);
            if (!(y == y) || std::fabs(y) > 8.0f) y = 0.0f;    // never pass a runaway on
            y *= gate_;
            lastWet_ = y;

            // ---- mix and the bypass crossfade ----
            act_ += actK_ * ((s.active ? 1.0f : 0.0f) - act_);
            if (!s.active && act_ < 1e-4f) act_ = 0.0f;
            const float eL = volG * (dryG * L + wetG * y), eR = volG * (dryG * R + wetG * y);
            if (act_ <= 0.0f) { outL[i] = L; outR[i] = R; }
            else if (act_ >= 1.0f) { outL[i] = eL; outR[i] = eR; }
            else { outL[i] = L + act_ * (eL - L); outR[i] = R + act_ * (eR - R); }
        }
        tapAge_ = std::min(tapAge_ + n, 1 << 30);
    }

private:
    // ------------------------------------------------------------------------------------------------ block setup
    void blockSetup(const Settings& s)
    {
        // tempo: the MPC's (Clock = MPC and the host has one), else tap, else the BPM knob
        if (s.bpm != lastBpmKnob_) { lastBpmKnob_ = s.bpm; tapBpm_ = 0.0f; }    // the knob takes the tempo back
        if (s.tapCount != lastTapCount_)
        {
            lastTapCount_ = s.tapCount;
            const float sec = (float)tapAge_ / fs_;
            if (sec > 0.12f && sec < 2.2f)
            {
                tapSec_[nTaps_ % 3] = sec; ++nTaps_;
                const int k = std::min(nTaps_, 3);
                float sum = 0.0f;
                for (int j = 0; j < k; ++j) sum += tapSec_[j];
                float b = 60.0f / (sum / (float)k);
                while (b < 60.0f) b *= 2.0f;
                while (b > 400.0f) b *= 0.5f;
                tapBpm_ = b;
            }
            else nTaps_ = 0;
            tapAge_ = 0;
        }
        const bool hostTempo = s.clockMpc && s.hostBpm > 20.0;
        if (hostTempo) bpm_ = (float)std::clamp(s.hostBpm, 20.0, 999.0);
        else bpm_ = tapBpm_ > 0.0f ? tapBpm_ : std::clamp(s.bpm, 60.0f, 400.0f);
        // song position: lock the step grid to the MPC's quarter notes while it plays
        const bool playing = hostTempo && s.hostPpq >= 0.0;
        if (playing)
        {
            if (!wasPlaying_) { pos_ = -1; lastIdx_ = gridIndex(s.hostPpq) - 1; }
            qpos_ = s.hostPpq;
        }
        wasPlaying_ = playing;

        // Retrigger fires on every change of the SEQUENCE FX switch
        if (s.sfxPress != lastSfxPress_)
        {
            lastSfxPress_ = s.sfxPress;
            if (s.sfx == 6) { pos_ = -1; forceTick_ = true; }
        }
        // Hold and Sine Hold capture again whenever the pedal is engaged or the mode is chosen
        if ((s.active && !lastActive_) || s.mode != lastMode_)
        {
            if (s.mode == 3 || s.mode == 4) { holdState_ = 1; holdCount_ = 0; armedFol_ = fol_; }
        }
        lastActive_ = s.active;
        lastMode_ = s.mode;
        if (forceTick_) { forceTick_ = false; lastIdx_ = gridIndex(qpos_) - 1; }
    }

    // the step grid: straight divisions are n steps per quarter; swing (and Gallop) pairs a long and a short step
    void gridShape(double& n, double& group) const
    {
        const Settings& s = cur_;
        n = 0.0; group = 0.0;
        const bool fx = s.sfxOn;
        switch (std::clamp(s.div, 0, 6))
        {
            case 0: n = 1; break;
            case 1: n = 2; break;
            case 2: group = 1.0; break;   // 1/8 swing: a quarter split 2/3 + 1/3
            case 3: n = 3; break;
            case 4: n = 4; break;
            case 5: group = 0.5; break;   // 1/16 swing
            default: n = 6; break;
        }
        if (fx && s.sfx == 0) { if (n > 0) n *= 2; else group *= 0.5; }                // 2x
        if (fx && s.sfx == 5) { const double T = n > 0 ? 1.0 / n : group * 0.5; n = 0; group = 1.5 * T; }   // Gallop
    }

    long gridIndex(double q) const
    {
        double n, g;
        gridShape(n, g);
        if (n > 0) return (long)std::floor(q * n);
        const double u = q / g, k = std::floor(u);
        return (long)k * 2 + ((u - k) >= 2.0 / 3.0 ? 1 : 0);
    }

    void gridTick(const Settings& s, int writeAt)
    {
        double n, g;
        gridShape(n, g);
        if (n > 0) { tickLen_ = 1.0 / n; tickStart_ = std::floor(qpos_ * n) / n; }
        else
        {
            const double u = qpos_ / g, k = std::floor(u);
            const bool second = (u - k) >= 2.0 / 3.0;
            tickStart_ = k * g + (second ? g * 2.0 / 3.0 : 0.0);
            tickLen_ = second ? g / 3.0 : g * 2.0 / 3.0;
        }
        stepSamples_ = std::max(16, (int)(tickLen_ * 60.0 / (double)bpm_ * (double)fs_));
        // BENT Jitter: the dirty timing cap stalls a step, fires it twice or late
        if (s.bend && s.bJitter > 0.0f && bRng_.uni() < s.bJitter / 127.0f * 0.5f)
        {
            const int what = bRng_.below(3);
            if (what == 0) { retrigger(s, writeAt); return; }                           // stall: same step again
            if (what == 1) { advance(s, writeAt, true); advance(s, writeAt, true); return; }   // a double fire
            pendingAdvance_ = (int)(bRng_.uni() * 0.4f * (float)stepSamples_);         // late
            return;
        }
        advance(s, writeAt, true);
    }

    void retrigger(const Settings& s, int writeAt)
    {
        sinceTick_ = 0;
        startStep(s, writeAt);
    }

    // move the sequence on one step (or not, under Pause / Freeze / Once)
    void advance(const Settings& s, int writeAt, bool fromGrid)
    {
        (void)fromGrid;
        sinceTick_ = 0;
        const int N = std::clamp(s.steps, 1, 8);
        if (pos_ >= N) pos_ = N - 1;
        const bool fx = s.sfxOn;
        frozen_ = fx && s.sfx == 7;
        if (pos_ < 0) pos_ = 0;
        else if (fx && (s.sfx == 4 || s.sfx == 7)) { /* Pause, Freeze: stay */ }
        else if (fx && s.sfx == 1 && pos_ >= N - 1) { /* Once: stop on the last step */ }
        else if (s.random || (fx && s.sfx == 8))
        {
            if (N > 1) { int r = rng_.below(N - 1); if (r >= pos_) ++r; pos_ = r; }   // never the same step twice
        }
        else
        {
            const int dir = (fx && s.sfx == 2) ? -1 : 1;
            const int stride = (fx && s.sfx == 3) ? 2 : 1;
            pos_ = ((pos_ + dir * stride) % N + N) % N;
        }
        startStep(s, writeAt);
    }

    int stepValue(const Settings& s, int p) const
    {
        const int N = std::clamp(s.steps, 1, 8);
        const int k = (p + std::clamp(s.rotate, 0, 7)) % N;
        return std::clamp(s.step[k], 0, kNumStepValues - 1);
    }

    int slotSemis(const Settings& s, int slot) const
    {
        slot = std::clamp(slot, 0, 7);
        if (s.scale >= kFirstUser) return std::clamp(s.user[std::clamp(s.scale - kFirstUser, 0, 2)][slot], -24, 19);
        int sl[8];
        scaleSlots(s.scale, sl);
        return sl[slot];
    }

    void startStep(const Settings& s, int writeAt)
    {
        // BENT Touch Cal: Ghost fires phantom keys, Stuck holds one down for a while
        if (s.bend && s.bTouch > 0)
        {
            if (ghostLeft_ > 0) { if (--ghostLeft_ == 0) ghostKey_ = -1; }
            else if (s.bTouch == 1 && bRng_.uni() < 0.3f) { ghostKey_ = bRng_.below(8); ghostLeft_ = 1; }
            else if (s.bTouch == 2 && bRng_.uni() < 0.2f) { ghostKey_ = bRng_.below(8); ghostLeft_ = 4 + bRng_.below(9); }
        }
        else { ghostKey_ = -1; ghostLeft_ = 0; }

        const int key = s.key >= 0 ? s.key : (s.bend ? ghostKey_ : -1);
        held_ = s.key;
        int v, semis;
        if (key >= 0)
        {
            v = 9 + key;           // a touch key plays its scale slot in the middle octave
            rest_ = false;
        }
        else
        {
            v = stepValue(s, std::max(0, pos_));
            rest_ = stepIsRest(v);
        }
        semis = foldSemis(slotSemis(s, stepSlot(v)) + stepOct(v));
        stepSemis_ = (float)semis;
        if (s.bend && s.bDrift > 0.0f) driftCents_ = (bRng_.uni() * 2.0f - 1.0f) * s.bDrift / 127.0f * 90.0f;
        else driftCents_ = 0.0f;

        // Glitch: grab the last step's worth of input; the step's slot picks speed and direction
        if (s.mode == 5 || s.mode == 7)
        {
            const int maxLen = (int)(0.5f * fs_);
            segLen_ = std::clamp(stepSamples_, (int)(0.02f * fs_), maxLen);
            segStart_ = writeAt - segLen_ + 1;
            const int ringN = (int)ring_.size();
            if (segStart_ < 0) segStart_ += ringN;
            segT_ = 0.0f;
            static const float kSpeed[8] = { 1.0f, 2.0f, 0.5f, -1.0f, -2.0f, -0.5f, 1.0f, 1.5f };
            const int slot = stepSlot(v);
            glitchSpeed_ = kSpeed[slot];
            glitchStutter_ = slot == 6;
            toyFx_ = slot;
        }
    }

    // ------------------------------------------------------------------------------------------------ control rate
    void control(const Settings& s)
    {
        // pitch: glide (ours) and the BENT slew spring
        const float target = stepSemis_ + driftCents_ * 0.01f;
        const float dt = (float)kCtl / fs_;
        if (s.bend && s.bSlew > 0.0f)
        {
            const float sl = s.bSlew / 127.0f;
            const float k = 600.0f * (1.0f - 0.85f * sl), damp = 2.0f * std::sqrt(k) * (0.9f - 0.75f * sl);
            semisV_ += (k * (target - semis_) - damp * semisV_) * dt;
            semis_ += semisV_ * dt;
        }
        else
        {
            const float g = glideSec(s.glide);
            if (g <= 0.0f) semis_ = target;
            else semis_ += (target - semis_) * std::min(1.0f, dt / g * 3.0f);
            semisV_ = 0.0f;
        }
        semis_ = std::clamp(semis_, -36.0f, 36.0f);
        ratio_ = std::exp2(semis_ / 12.0f);

        // BENT Grain: the window cap
        if (s.bend && s.bGrain > 0.0f)
        {
            const float g = s.bGrain / 127.0f;
            grainLfo_ += dt * (0.7f + 6.0f * g);
            grainLfo_ -= std::floor(grainLfo_);
            const float ms = 36.0f * (1.0f + 1.2f * g) * (1.0f + 0.5f * g * Tables::look(Tables::get().sine, grainLfo_));
            sh1_.setWindowMs(ms); sh2_.setWindowMs(ms);
            sh1_.setGrain(g); sh2_.setGrain(g);
        }
        else { sh1_.setWindowMs(36.0f); sh2_.setWindowMs(36.0f); sh1_.setGrain(0.0f); sh2_.setGrain(0.0f); }

        // the touch key: a press (or a new key) plays at once, a release hands back to the sequence
        if (s.key != keyState_)
        {
            keyState_ = s.key;
            startStep(s, rw_ > 0 ? rw_ - 1 : 0);
        }
        tone01Set(s.opt);
    }

    // ------------------------------------------------------------------------------------------------ voices
    float tone(float y, float opt01)
    {
        // 64 = flat; under it a low-pass closes to 500 Hz, over it a high-pass opens to 1.6 kHz (our reading)
        if (opt01 < 0.495f) return toneLp_.lp(y);
        if (opt01 > 0.505f) return toneHp_.hp(y);
        return y;
    }
    void tone01Set(float opt)
    {
        const float u = std::clamp(opt / 127.0f, 0.0f, 1.0f);
        if (u < 0.5f) toneLp_.setHz(500.0f * std::pow(36.0f, u * 2.0f), fs_);
        else toneHp_.setHz(20.0f * std::pow(80.0f, (u - 0.5f) * 2.0f), fs_);
    }

    inline float shiftIn(float x, bool bend, const Settings& s)
    {
        if (!bend || s.bSmear <= 0.0f) return x;
        // BENT Smear: the wet output soldered back into the shifter's input
        return x + std::tanh(lastWet_ * 1.2f) * (s.bSmear / 127.0f) * 0.82f;
    }

    float bendOut(float y, const Settings& s)
    {
        if (s.bCrush <= 0.0f) return y;
        const float c = s.bCrush / 127.0f;
        const int hold = 1 + (int)(c * 7.0f);
        if (++bCrushCnt_ >= hold) { bCrushCnt_ = 0; bCrushHold_ = y; }
        const float q = std::exp2(15.0f - 11.0f * c);
        return std::round(bCrushHold_ * q) / q;
    }

    void armSineHold()
    {
        if (holdState_ != 1) return;
        if (trk_.hz > 0.0f && trk_.conf > 0.5f && fol_ > 0.01f)
        {
            if (++holdCount_ > (int)(0.06f * fs_)) { heldHz_ = trk_.hz; heldAmp_ = fol_ * 1.15f; holdState_ = 2; }
        }
        else holdCount_ = 0;
    }

    float holdSample(float x)
    {
        const int L = (int)std::min<size_t>(hold_.size() - 8, (size_t)(0.32f * fs_));
        const int X = (int)(0.08f * fs_);
        if (holdState_ == 1)
        {
            // armed: catch the sound playing now, or wait for one and let it ring for L samples first
            if (armedFol_ > 0.02f) holdCount_ = L;               // already sounding: hold the last 0.3 s at once
            else if (fol_ > 0.008f) ++holdCount_;
            else if (holdCount_ < L / 2) holdCount_ = 0;
            if (holdCount_ >= L)
            {
                const int ringN = (int)ring_.size();
                int r = rw_ - L;
                if (r < 0) r += ringN;
                for (int i = 0; i < L; ++i) { hold_[(size_t)i] = ring_[(size_t)r]; if (++r >= ringN) r = 0; }
                holdLen_ = L; holdPos_ = 0; holdState_ = 2;
            }
            return x;
        }
        if (holdState_ != 2 || holdLen_ <= X * 2) return x;
        // a loop of L - X samples, its head crossfaded with its tail
        const int loop = holdLen_ - X;
        float y;
        if (holdPos_ < X)
        {
            const float a = (float)holdPos_ / (float)X;
            y = hold_[(size_t)holdPos_] * a + hold_[(size_t)(holdPos_ + loop)] * (1.0f - a);
        }
        else y = hold_[(size_t)holdPos_];
        if (++holdPos_ >= loop) holdPos_ = 0;
        return y;
    }

    inline float ringAt(float pos) const
    {
        const int ringN = (int)ring_.size();
        int i = (int)std::floor(pos);
        const float f = pos - (float)i;
        i %= ringN; if (i < 0) i += ringN;
        const int j = i + 1 >= ringN ? 0 : i + 1;
        return ring_[(size_t)i] + (ring_[(size_t)j] - ring_[(size_t)i]) * f;
    }

    float glitchSample(float speed, bool stutter)
    {
        const float len = (float)(stutter ? std::max(16, segLen_ / 4) : segLen_);
        float off = segT_ * speed;
        segT_ += 1.0f;
        off = std::fmod(off, len);
        if (off < 0.0f) off += len;
        // a 2 ms fade at the loop's seam
        const float fade = std::min(1.0f, std::min(off, len - off) / (0.002f * fs_));
        return ringAt((float)segStart_ + off) * fade;
    }

    float toySample(float x, int writeAt, float ph, bool bend, const Settings& s)
    {
        (void)writeAt;
        switch (toyFx_)
        {
            case 0: return sh1_.process(shiftIn(x, bend, s), 2.0f * ratioDrift());     // Oct Up
            case 1: return sh1_.process(shiftIn(x, bend, s), 0.5f * ratioDrift());     // Oct Down
            case 2:                                                                     // Ring
            {
                ringPh_ += 330.0f * ratio_ / fs_; ringPh_ -= std::floor(ringPh_);
                return x * Tables::look(Tables::get().sine, ringPh_) * 1.1f;
            }
            case 3:                                                                     // Crush
            {
                if (++crushCnt_ >= 6) { crushCnt_ = 0; crushHold_ = std::round(x * 24.0f) / 24.0f; }
                return crushHold_;
            }
            case 4:                                                                     // Trem
            {
                tremPh_ += 14.0f / fs_; tremPh_ -= std::floor(tremPh_);
                return x * (0.15f + 0.85f * Tables::look(Tables::get().hann, tremPh_));
            }
            case 5: return glitchSample(-1.0f, false);                                  // Reverse
            case 6:                                                                     // Sweep: a low-pass falls
            {
                sweep_.setHz(9000.0f * std::pow(0.03f, ph), fs_);
                return sweep_.lp(x);
            }
            default: return glitchSample(1.0f, true);                                   // Stutter
        }
    }
    float ratioDrift() const { return std::exp2(driftCents_ / 1200.0f); }

    // ------------------------------------------------------------------------------------------------ state
    Settings cur_;
    float fs_ = 48000.0f;
    Shifter sh1_, sh2_;
    Tracker trk_;
    std::vector<float> ring_, hold_;
    int rw_ = 0;
    // clock
    double qpos_ = 0.0, tickStart_ = 0.0, tickLen_ = 0.5;
    long lastIdx_ = -1;
    int pos_ = -1, stepSamples_ = 2000, sinceTick_ = 0, pendingAdvance_ = -1;
    float bpm_ = 120.0f, lastBpmKnob_ = 120.0f, tapBpm_ = 0.0f, tapSec_[3] = { 0.5f, 0.5f, 0.5f };
    int tapAge_ = 1 << 30, nTaps_ = 0, lastTapCount_ = 0, lastSfxPress_ = 0;
    bool wasPlaying_ = false, forceTick_ = false, frozen_ = false, rest_ = false, lastActive_ = false;
    int lastMode_ = -1, held_ = -1, keyState_ = -1, ctl_ = 0;
    Rng rng_, bRng_{ 0x9e3779b9u };
    // voice
    float gate_ = 0.0f, slewK_ = 0.01f, actK_ = 0.003f, act_ = 1.0f;
    float semis_ = 0.0f, semisV_ = 0.0f, stepSemis_ = 0.0f, ratio_ = 1.0f, driftCents_ = 0.0f, grainLfo_ = 0.0f;
    float fol_ = 0.0f, folA_ = 0.01f, folR_ = 0.001f, sinePh_ = 0.0f, subPh_ = 0.0f;
    int holdState_ = 0, holdLen_ = 0, holdPos_ = 0, holdCount_ = 0;
    float heldHz_ = 0.0f, heldAmp_ = 0.0f;
    int segStart_ = 0, segLen_ = 1, toyFx_ = 0;
    float segT_ = 0.0f, glitchSpeed_ = 1.0f;
    bool glitchStutter_ = false;
    OnePole toneLp_, toneHp_, sqPre_, sqPost_, sweep_;
    float ringPh_ = 0.0f, tremPh_ = 0.0f, crushHold_ = 0.0f;
    int crushCnt_ = 0, bCrushCnt_ = 0;
    float bCrushHold_ = 0.0f, armedFol_ = 0.0f;
    float lastWet_ = 0.0f;
    int ghostKey_ = -1, ghostLeft_ = 0;
};

}  // namespace tll
