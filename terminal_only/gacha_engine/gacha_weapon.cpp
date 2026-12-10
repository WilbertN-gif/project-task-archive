// Gacha engine recycled from the HSR Warp Simulator (Brilliant Fixation banner formula).
// One-shot program for Python:  reads one line on stdin, prints the result on stdout.
//
//   stdin : <pity> <pity_sr> <guaranteed> <count>        e.g.  34 7 0 10
//   stdout: <pity> <pity_sr> <guaranteed>                (new state, first line)
//           <RARITY> <featured>                          (one line per pull, e.g. "SSR 1", "SR 0", "R 0")
//
// 5* -> SSR, 4* -> SR, 3* -> R. Python picks the actual item from the rarity/featured flag.
#include <chrono>
#include <cstdint>
#include <iostream>
#include <random>
#include <string>

using std::cin;
using std::cout;

// ---- settings (all probabilities are out of 100000, same scale as the old seed5()) ----
const int SSR_BASE        = 2000;    // 2.0%
const int SR_BASE         = 18500;   // 18.5%   (R is whatever is left: 79.5%)
const int SOFT_START      = 65;      // soft pity starts after pull 65 (first boosted pull is 66)
const int HARD_PITY       = 80;      // SSR guaranteed on pull 80
const int SR_PITY         = 10;      // at least one SR or better every 10 pulls
const int FEATURED_CHANCE = 50;      // % chance an SSR is the Rate-Up item (old code: 75; the popup text says 50)

// each boosted pull adds the same step; after (HARD - SOFT_START) steps the SSR chance is exactly 100%
const int SOFT_STEPS = HARD_PITY - SOFT_START;   // 15

// ---- random numbers (same method as the old seed5()) ----
// Seeding: mix several sources. On some Windows/MinGW builds std::random_device is NOT random
// (same value every run), and every Python call is a new process, so rely on more than one source.
std::mt19937 makeRng() {
    std::random_device rd;
    unsigned long long t = (unsigned long long)std::chrono::high_resolution_clock::now().time_since_epoch().count();
    unsigned long long a = (unsigned long long)(std::uintptr_t)&rd;   // stack address (varies with ASLR)
    std::seed_seq seq{(unsigned)rd(), (unsigned)rd(), (unsigned)rd(), (unsigned)rd(),
                      (unsigned)t, (unsigned)(t >> 32), (unsigned)a, (unsigned)(a >> 32)};
    return std::mt19937(seq);
}
std::mt19937 mt = makeRng();   // random_device: a new process per call must not repeat results

unsigned int seed5() {
    unsigned int seed;
    do {
        seed = mt();
    } while (seed >= 4294900000u);   // reject the uneven tail so every value 0..99999 is equally likely
    return seed % 100000;
}

struct State {
    int  pity       = 0;      // pulls since the last SSR        (old: lim_lc_pity5)
    int  pitySR     = 0;      // pulls since the last SR or SSR  (old: lim_lc_pity4)
    bool guaranteed = false;  // next SSR is guaranteed featured (old: rateup_lc5)
};

struct Result {
    const char* rarity;
    bool featured;
};

Result pullOnce(State& s) {
    int rng = seed5();
    s.pity++;
    s.pitySR++;

    // soft pity: the old "lim_lc_softpity" counter, derived from pity instead of stored
    int soft  = s.pity > SOFT_START ? s.pity - SOFT_START : 0;
    int shift = (100000 - SSR_BASE) * soft / SOFT_STEPS;   // reaches 98000 at pull 80
    int ssrLimit = SSR_BASE + shift;                        // rng below this  -> SSR
    int srLimit  = SSR_BASE + SR_BASE + shift;              // rng below this  -> SR

    if (s.pity >= HARD_PITY || rng < ssrLimit) {            // SSR
        s.pity = 0;
        s.pitySR = 0;
        bool featured = s.guaranteed || (int)(mt() % 100) < FEATURED_CHANCE;
        s.guaranteed = !featured;                           // lost the 50/50 -> next SSR is guaranteed
        return {"SSR", featured};
    }
    if (s.pitySR >= SR_PITY || rng < srLimit) {             // SR
        s.pitySR = 0;
        return {"SR", false};
    }
    return {"R", false};
}

int main() {
    State s;
    int count, guaranteed;
    if (!(cin >> s.pity >> s.pitySR >> guaranteed >> count) ||
        s.pity < 0 || s.pity >= HARD_PITY || s.pitySR < 0 || s.pitySR >= SR_PITY ||
        (guaranteed != 0 && guaranteed != 1) || count < 1 || count > 1000000) {
        std::cerr << "bad input\n";
        return 1;
    }
    s.guaranteed = guaranteed != 0;

    std::string out;
    for (int i = 0; i < count; i++) {
        Result r = pullOnce(s);
        out += std::string(r.rarity) + " " + (r.featured ? "1" : "0") + "\n";
    }
    cout << s.pity << " " << s.pitySR << " " << (s.guaranteed ? 1 : 0) << "\n" << out;
    return 0;
}
