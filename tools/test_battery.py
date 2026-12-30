# SPDX-License-Identifier: GPL-3.0-only
"""Extract the two portions of Meter.tick that poll UIKit and process frame times."""
from pathlib import Path
import sys

meter = (Path(__file__).resolve().parents[1] / "app/mangohud/Meter.mm").read_text()
tick = meter.split("- (void)tick {", 1)[1].split("\n}", 1)[0]
poll = tick.split("bool any = false;", 1)[1].split("HUDElements.scanout_refresh", 1)[0]
poll = poll.replace("_clock.targetTimestamp", "now")
poll = poll.replace("battery = UIDevice.currentDevice.batteryLevel;", "levels++;")
poll = poll.replace("charging = UIDevice.currentDevice.batteryState >= UIDeviceBatteryStateCharging;", "states++;")
loop = tick[tick.index("    for (int i = 0; i < n; i++)"):]
loop = loop.replace("[self draw]", "draw()")
Path(sys.argv[1]).write_text("""
#include <cstdio>
#include <cstdint>
#include <vector>
static struct { std::vector<double> gamescope_debug_app{0}; } HUDElements;
static int levels, states, samples, draws, _stats, _params;
static double _last, _batteryAt;
static void draw() { draws++; }
static void update_hud_info_with_frametime(int,int,int,uint64_t) { samples++; }
static void tick(double now, double *times, int n) {
    bool any = false;
""" + poll + loop + """
}
int main() {
    int failed = 0;
    for (int hz : {60, 120}) {
        levels = states = samples = draws = 0;
        _batteryAt = _last = 0;
        for (int i = 0; i < 2*hz; i++) {
            double t = 5.0 + double(i)/hz;
            double times[] = {t - .001, t};
            tick(t, times, 2);
        }
        printf("hz=%d level=%d state=%d samples=%d draws=%d\\n", hz, levels, states, samples, draws);
        failed |= levels != 2 || states != 2 || samples != 4*hz || draws != 2*hz;
        tick(1, nullptr, 0);
        failed |= levels != 3 || states != 3 || draws != 2*hz;
    }
    return failed;
}
""")
