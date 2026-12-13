// Tralalaz.cpp - Tralalaz: an arpeggiator made of pitch shifts, for standalone MPCs, modelled on the Bananana Effects
// TARARIRA pedal. Whatever you play is walked through an 8-step sequence of a scale, in time with the MPC.
//
// SPDX-License-Identifier: MIT
//
// Signal flow and the sequencer: src/tll_engine.h. Parameters: src/tll_params.h (order frozen once released).
//
// Threads: built the MoodRing 0.1.3 / Hybridz way. Tralalaz never calls the host (the one exception: after a preset pick, see gc_preset_report.h), never writes its own parameters and
// starts no threads. prepare()/reset() only raise a flag; the engine is prepared and reset at the start of the next
// block, on the audio thread. Footswitches and touch keys are read as parameter changes on the audio thread:
// every change of Tap is a tap, every change of Seq FX On also fires Retrigger, the latest touch key pressed wins.
// So they work whether the MPC springs the buttons back (momentary) or latches them.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract). The pedal's MIDI clock and
// MIDI note control become Clock = MPC (the MPC's own tempo and song position).

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "tll_engine.h"
#include "tll_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace tlp;

namespace {

std::vector<std::string> names(const char* const* n, int count)
{
    std::vector<std::string> v;
    for (int i = 0; i < count; ++i) v.push_back(n[i]);
    return v;
}

// ---- factory programs ------------------------------------------------------------------------------------------
struct Prog
{
    const char* name;
    int mode, scale, div, steps, env;
    int step[8];
    float dry, wet, opt;
    int sfx;
    bool random;
    float glide;
    // BENT (0 = off)
    float grain, slew, jitter, smear, drift, crush;
    int touch;
};

// step values: 0 Rest, 1..8 Lo1..Lo8, 9..16 = 1..8, 17..24 Hi1..Hi8
const Prog kProgs[] = {
    // name              mode sc div st env  steps                               dry  wet  opt  sfx rnd glide
    { "Init",               0, 0,  4, 8, 0, { 9, 11, 13, 16, 13, 11, 10, 12 }, 100, 78,  64,  0, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Music Box",          3, 14, 4, 8, 2, { 9, 11, 13, 14, 15, 14, 13, 11 },  85, 100, 30,  6, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Stairwell",          0, 0,  4, 8, 1, { 9, 10, 11, 12, 13, 14, 15, 16 },  95, 90,  50,  2, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Cathedral Ladder",   2, 4,  1, 8, 0, { 9, 13, 16, 13, 17, 13, 16, 11 },  90, 80,  70,  0, false, 6,   0, 0, 0, 0, 0, 0, 0 },
    { "Pentatonic Rain",    0, 16, 4, 8, 2, { 13, 15, 17, 15, 14, 11, 9, 11 },  95, 90,  40,  8, true,  0,   0, 0, 0, 0, 0, 0, 0 },
    { "Chiptune Arp",       6, 18, 6, 6, 1, { 12, 13, 14, 15, 14, 13, 0, 0 },   70, 85,  20,  0, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Sine Flute",         1, 2,  1, 8, 3, { 9, 13, 11, 14, 12, 16, 13, 10 },  85, 95,  25,  4, false, 12,  0, 0, 0, 0, 0, 0, 0 },
    { "Held Choir",         4, 10, 1, 4, 0, { 9, 12, 13, 16, 0, 0, 0, 0 },      70, 95,  45,  7, false, 10,  0, 0, 0, 0, 0, 0, 0 },
    { "Fifths Machine",     0, 25, 4, 8, 1, { 13, 14, 15, 14, 13, 12, 11, 12 },100, 85,  64,  3, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Bass Walker",        0, 11, 1, 8, 1, { 1, 3, 5, 8, 9, 8, 5, 3 },         90, 90,  25,  2, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Tape Glitch",        5, 0,  4, 8, 0, { 9, 10, 11, 12, 13, 14, 15, 16 },  80, 90,  64,  6, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Toy Box Parade",     7, 0,  4, 8, 0, { 9, 10, 11, 12, 13, 14, 15, 16 },  85, 85,  64,  8, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Hirajoshi Steps",    0, 29, 6, 6, 2, { 9, 11, 12, 14, 16, 13, 0, 0 },    95, 85,  50,  5, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Gallop Organ",       2, 8,  4, 8, 1, { 9, 13, 16, 13, 10, 13, 15, 13 }, 85, 80,  60,  5, false, 0,   0, 0, 0, 0, 0, 0, 0 },
    { "Bent: Spiral Stairs",0, 0,  4, 8, 0, { 9, 11, 13, 16, 13, 11, 10, 12 },  90, 80,  64,  0, false, 0,   0, 0, 0, 70, 0, 0, 0 },
    { "Bent: Ghost Fingers",0, 14, 4, 8, 1, { 9, 11, 13, 14, 15, 14, 13, 11 },  95, 85,  50,  0, false, 0,   0, 0, 40, 0, 30, 0, 1 },
    { "Bent: Warped Grains",0, 16, 1, 8, 0, { 13, 15, 17, 15, 14, 11, 9, 11 },  85, 85,  64,  0, false, 0,  90, 60, 0, 0, 0, 0, 0 },
    { "Bent: Broken Toy",   7, 0,  4, 8, 0, { 9, 10, 11, 12, 13, 14, 15, 16 },  85, 80,  64,  0, false, 0,   0, 0, 60, 0, 0, 70, 2 },
};
constexpr int kNumProgs = (int)(sizeof kProgs / sizeof kProgs[0]);

}  // namespace

class Tralalaz : public mpc::Plugin
{
public:
    Tralalaz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto ch = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };

        // VOLUME knob pages
        knob("vol", "Volume", 100);     // master, square law, 100 = unity (parameter 0: the host nudges it, harmless)
        knob("dry", "Dry", 100);        // the clean signal
        knob("wet", "Wet", 78);         // the sequenced, shifted signal
        knob("opt", "Option", 64);      // per mode: Filter (64 flat) / 5th Mix / Root Mix / Oct Mix
        // MODE/SCALE/SFX knob pages
        ch("mode", "Mode", names(tll::modeNames(), 8), 0);
        ch("scale", "Scale", names(tll::scaleNames(), tll::kNumScales), 0);
        ch("sfx", "Seq FX", names(tll::sfxNames(), 9), 0);
        // BPM/DIV/STEP knob pages
        addParam(intParam("bpm", "BPM", 60, 400, 120));
        ch("div", "Divide", names(tll::divNames(), 7), 4);
        addParam(intParam("steps", "Steps", 1, 8, 8));
        // SEQUENCE knob: the scroll mode, then the eight steps
        addParam(intParam("rotate", "Rotate", 0, 7, 0));
        static const char* const kSid[8] = { "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8" };
        static const char* const kSnm[8] = { "Step 1", "Step 2", "Step 3", "Step 4", "Step 5", "Step 6", "Step 7", "Step 8" };
        const int defStep[8] = { 9, 11, 13, 16, 13, 11, 10, 12 };
        for (int i = 0; i < 8; ++i) ch(kSid[i], kSnm[i], names(tll::stepNames(), tll::kNumStepValues), defStep[i]);
        // tact buttons
        ch("clock", "Clock", { "Internal", "MPC" }, 1);
        addParam(boolParam("random", "Random", false));
        ch("env", "Envelope", names(tll::envNames(), 4), 0);
        // footswitches
        addParam(boolParam("active", "Active", true));
        addParam(boolParam("sfx_on", "Seq FX Sw", false));
        addParam(boolParam("tap", "Tap", false));
        // touch keys
        static const char* const kKid[8] = { "k1", "k2", "k3", "k4", "k5", "k6", "k7", "k8" };
        static const char* const kKnm[8] = { "Key 1", "Key 2", "Key 3", "Key 4", "Key 5", "Key 6", "Key 7", "Key 8" };
        for (int i = 0; i < 8; ++i) addParam(boolParam(kKid[i], kKnm[i], false));
        // user scales
        static std::string uid[24], unm[24];
        for (int u = 0; u < 3; ++u)
            for (int k = 0; k < 8; ++k)
            {
                const int j = u * 8 + k;
                char b[32];
                std::snprintf(b, sizeof b, "u%d_%d", u + 1, k + 1); uid[j] = b;
                std::snprintf(b, sizeof b, "U%d Note %d", u + 1, k + 1); unm[j] = b;
                addParam(intParam(uid[j].c_str(), unm[j].c_str(), -24, 19, tll::defaultUserNote(u, k)));
            }
        // ours
        knob("glide", "Glide", 0);
        // BENT (GC-64)
        knob("b_grain", "Grain", 0);
        knob("b_slew", "Slew", 0);
        knob("b_jitter", "Jitter", 0);
        knob("b_smear", "Smear", 0);
        knob("b_drift", "Drift", 0);
        knob("b_crush", "Crush", 0);
        ch("b_touch", "Touch Cal", { "Stock", "Ghost", "Stuck" }, 0);
        addParam(boolParam("b_bend", "Bend", false));
        if (numParams() != kNumParams) mpc::log("Tralalaz: parameter count mismatch");

        addPrograms();
    }

    void prepare(double sampleRate, int maxBlockSize) override
    {
        (void)maxBlockSize;
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }
        tll::Settings s;
        fillSettings(s, ctx.transport);
        engine_.set(s);
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, ctx.numFrames);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        if (index == kVol || index == kDry || index == kWet)
        {
            const float g = tll::levelGain(v);
            if (g <= 0.0f) { out = "Off"; return true; }
            std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g)); out = buf; return true;
        }
        if (index == kOpt)
        {
            const int mode = getInt(kMode);
            const float u = v / 127.0f;
            if (mode == 0 || mode == 5 || mode == 7)
            {
                if (iv == 64) { out = "Flat"; return true; }
                if (u < 0.5f) { std::snprintf(buf, sizeof buf, "LP %.1fk", 0.5 * std::pow(36.0, u * 2.0)); out = buf; return true; }
                std::snprintf(buf, sizeof buf, "HP %d Hz", (int)std::lround(20.0 * std::pow(80.0, (u - 0.5) * 2.0))); out = buf; return true;
            }
            std::snprintf(buf, sizeof buf, "%s %d%%", tll::optionName(mode), (int)std::lround(u * 100.0f)); out = buf; return true;
        }
        if (index == kBpm) { std::snprintf(buf, sizeof buf, "%d BPM", iv); out = buf; return true; }
        if (index == kSteps) { std::snprintf(buf, sizeof buf, "%d step%s", iv, iv == 1 ? "" : "s"); out = buf; return true; }
        if (index == kRotate) { std::snprintf(buf, sizeof buf, iv ? "+%d" : "0", iv); out = buf; return true; }
        if (index >= kStep1 && index <= kStep8)
        {
            // the step's slot and the interval it plays in the current scale
            const int sv = std::clamp(iv, 0, tll::kNumStepValues - 1);
            if (tll::stepIsRest(sv)) { out = "Rest"; return true; }
            if (getInt(kMode) == 7) { std::snprintf(buf, sizeof buf, "%s", tll::toyNames()[tll::stepSlot(sv)]); out = buf; return true; }
            const int st = tll::foldSemis(slotSemis(tll::stepSlot(sv)) + tll::stepOct(sv));
            std::snprintf(buf, sizeof buf, "%s %+d", tll::stepNames()[sv], st); out = buf; return true;
        }
        if (index >= kUser && index <= kUserLast) { std::snprintf(buf, sizeof buf, "%+d st", iv); out = buf; return true; }
        if (index == kGlide)
        {
            const float g = tll::glideSec(v);
            if (g <= 0.0f) { out = "Off"; return true; }
            std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(g * 1000.0f)); out = buf; return true;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv); out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Tralalaz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('T', 'r', 'l', 'z');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 48000;   // Hold rings on until bypassed; a second covers the envelope and the shifter
        return i;
    }

    int slotSemis(int slot)
    {
        const int sc = getInt(kScale);
        if (sc >= tll::kFirstUser) return getInt(kUser + (sc - tll::kFirstUser) * 8 + std::clamp(slot, 0, 7));
        int sl[8];
        tll::scaleSlots(sc, sl);
        return sl[std::clamp(slot, 0, 7)];
    }

    void fillSettings(tll::Settings& s, const mpc::Transport& tr)
    {
        s.vol = get(kVol); s.dry = get(kDry); s.wet = get(kWet); s.opt = get(kOpt);
        s.mode = std::clamp(getInt(kMode), 0, 7);
        s.scale = std::clamp(getInt(kScale), 0, tll::kNumScales - 1);
        s.sfx = std::clamp(getInt(kSfx), 0, 8);
        s.bpm = get(kBpm);
        s.div = std::clamp(getInt(kDiv), 0, 6);
        s.steps = std::clamp(getInt(kSteps), 1, 8);
        s.rotate = std::clamp(getInt(kRotate), 0, 7);
        for (int i = 0; i < 8; ++i) s.step[i] = std::clamp(getInt(kStep1 + i), 0, tll::kNumStepValues - 1);
        s.clockMpc = getInt(kClock) == 1;
        s.random = getBool(kRandom);
        s.env = std::clamp(getInt(kEnv), 0, 3);
        s.active = getBool(kActive);
        s.sfxOn = getBool(kSfxOn);
        // edges, counted here on the audio thread
        const bool tap = getBool(kTap);
        if (tap != lastTap_) { lastTap_ = tap; ++tapCount_; }
        s.tapCount = tapCount_;
        if (s.sfxOn != lastSfx_) { lastSfx_ = s.sfxOn; ++sfxPress_; }
        s.sfxPress = sfxPress_;
        for (int k = 0; k < 8; ++k)
        {
            const bool on = getBool(kKey1 + k);
            if (on && !keyOn_[k]) keyOrder_[k] = ++keyClock_;
            keyOn_[k] = on;
        }
        int best = -1;
        for (int k = 0; k < 8; ++k) if (keyOn_[k] && (best < 0 || keyOrder_[k] > keyOrder_[best])) best = k;
        s.key = best;
        for (int u = 0; u < 3; ++u)
            for (int k = 0; k < 8; ++k) s.user[u][k] = getInt(kUser + u * 8 + k);
        s.glide = get(kGlide);
        s.bend = getBool(kBend);
        s.bGrain = get(kBGrain); s.bSlew = get(kBSlew); s.bJitter = get(kBJitter); s.bSmear = get(kBSmear);
        s.bDrift = get(kBDrift); s.bCrush = get(kBCrush); s.bTouch = std::clamp(getInt(kBTouch), 0, 2);
        s.hostBpm = (tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0) ? tr.bpm : 0.0;
        s.hostPpq = (s.hostBpm > 0.0 && tr.playing && tr.ppqValid) ? tr.ppqPos : -1.0;
    }

    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        for (int p = 0; p < kNumProgs; ++p)
        {
            const Prog& g = kProgs[p];
            std::vector<float> v = def;
            v[kMode] = (float)g.mode; v[kScale] = (float)g.scale; v[kDiv] = (float)g.div; v[kSteps] = (float)g.steps;
            v[kEnv] = (float)g.env;
            for (int i = 0; i < 8; ++i) v[(size_t)(kStep1 + i)] = (float)g.step[i];
            v[kDry] = g.dry; v[kWet] = g.wet; v[kOpt] = g.opt; v[kSfx] = (float)g.sfx; v[kRandom] = g.random ? 1.0f : 0.0f;
            v[kGlide] = g.glide;
            v[kBGrain] = g.grain; v[kBSlew] = g.slew; v[kBJitter] = g.jitter; v[kBSmear] = g.smear;
            v[kBDrift] = g.drift; v[kBCrush] = g.crush; v[kBTouch] = (float)g.touch;
            const bool bent = g.grain > 0 || g.slew > 0 || g.jitter > 0 || g.smear > 0 || g.drift > 0 || g.crush > 0 || g.touch > 0;
            v[kBend] = bent ? 1.0f : 0.0f;
            addProgram(g.name, v);
        }
    }

    tll::Engine engine_;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    bool lastTap_ = false, lastSfx_ = false, keyOn_[8] = {};
    int tapCount_ = 0, sfxPress_ = 0, keyClock_ = 0, keyOrder_[8] = {};
};

GC_PLUGIN_ENTRY(Tralalaz)
