// Character banner gacha engine (rate-up character + 14 standard SSR characters).
// One-shot program for Python: reads one line on stdin, prints the result on stdout.
//
//   stdin : <pity> <count>                e.g.  34 10
//   stdout: <pity>                        (new state, first line)
//           <RARITY> <featured>           (one line per pull, e.g. "SSR 1", "SR 0", "R 0")
//
// pity = pulls since the last RATE-UP character (standard SSRs do NOT reset it).
//
// SR bonus: ONLY when count == 10, the 10-pull is guaranteed at least one SR or better
// (if the first 9 pulls had none, the 10th is upgraded to SR). Single pulls get no such
// guarantee, and nothing is carried between pulls, so there is no pity_sr state.
//
// Same output format as the weapon engine, so Python can parse both the same way.
// For "SSR 0" Python picks one of the 14 standard characters (uniform, 1/14 each).
#include <chrono>
#include <cstdint>
#include <iostream>
#include <random>
#include <string>

using std::cin;
using std::cout;

// ---- settings (probabilities out of 100000) ----
const int FEATURED_RATE = 700;     // 0.7%  rate-up character
const int STD_SSR_RATE  = 2300;    // 2.3%  shared by the other 14 SSR characters
const int SR_RATE       = 18500;   // 18.5% (R is the rest: 78.5%)

const int HALF_PITY     = 100;     // pull 100 (after 99 misses): guaranteed SSR, 50/50 rate-up
const int HARD_PITY     = 200;     // pull 200 (after 199 misses): guaranteed rate-up
const int FIFTY_FIFTY   = 50;      // % chance the pull-100 SSR is the rate-up
const int BONUS_PULLS   = 10;      // the SR-or-better guarantee only applies to a pull batch of this size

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
std::mt19937 mt = makeRng();

unsigned int seed5() {
    unsigned int seed;
    do {
        seed = mt();
    } while (seed >= 4294900000u);   // reject uneven tail -> 0..99999 equally likely
    return seed % 100000;
}

struct State {
    int pity = 0;   // pulls since last rate-up
};

struct Result {
    const char* rarity;
    bool featured;
};

// forceSR: this is the last pull of a 10-pull that has had no SR+ yet -> an R becomes an SR
Result pullOnce(State& s, bool forceSR) {
    int rng = seed5();
    s.pity++;

    // 1) pull 200 (or later, if loaded state is somehow past it): guaranteed rate-up
    if (s.pity >= HARD_PITY) {
        s.pity = 0;
        return {"SSR", true};
    }

    // 2) pull 100: guaranteed SSR, 50/50
    if (s.pity == HALF_PITY) {
        bool featured = seed5() < FIFTY_FIFTY * 1000;
        if (featured) s.pity = 0;      // got the rate-up -> counter resets
        return {"SSR", featured};      // a standard SSR keeps counting toward 200
    }

    // 3) normal roll
    if (rng < FEATURED_RATE) {                       // rate-up SSR
        s.pity = 0;
        return {"SSR", true};
    }
    if (rng < FEATURED_RATE + STD_SSR_RATE)          // standard SSR (pity NOT reset)
        return {"SSR", false};
    if (forceSR || rng < FEATURED_RATE + STD_SSR_RATE + SR_RATE)   // SR
        return {"SR", false};
    return {"R", false};
}

int main() {
    State s;
    int count;
    if (!(cin >> s.pity >> count) || s.pity < 0 || s.pity >= HARD_PITY ||
        count < 1 || count > 1000000) {
        std::cerr << "bad input\n";
        return 1;
    }

    bool bonus = (count == BONUS_PULLS);   // SR guarantee only for a 10-pull
    bool gotSRplus = false;

    std::string out;
    for (int i = 0; i < count; i++) {
        bool last = (i == count - 1);
        Result r = pullOnce(s, bonus && last && !gotSRplus);
        if (std::string(r.rarity) != "R") gotSRplus = true;   // "SR" or "SSR"
        out += std::string(r.rarity) + " " + (r.featured ? "1" : "0") + "\n";
    }
    cout << s.pity << "\n" << out;
    return 0;
}
