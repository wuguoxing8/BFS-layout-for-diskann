#!/usr/bin/env python3
import argparse
import os
from datetime import datetime

import matplotlib.pyplot as plt


def parse_time_to_seconds(t_str, ampm):
    t = datetime.strptime(f"{t_str} {ampm}", "%I:%M:%S %p")
    return t.hour * 3600 + t.minute * 60 + t.second


def parse_pidstat(pidstat_path):
    cpu_usr = []
    cpu_sys = []
    cpu_wait = []
    kb_rd_samples = []

    with open(pidstat_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("Linux") or "UID" in line:
                continue
            parts = line.split()
            if len(parts) < 9:
                continue
            time_str, ampm = parts[0], parts[1]
            if not parts[2].isdigit():
                continue

            # Detect CPU vs IO line by column count.
            # CPU line: %usr %system %guest %wait %CPU CPU Command
            # IO line: kB_rd/s kB_wr/s kB_ccwr/s iodelay Command
            if "%" in parts[4] or "." in parts[4]:
                # Heuristic: CPU line has %CPU at index 8
                if len(parts) >= 10 and parts[4].replace(".", "", 1).isdigit():
                    ts = parse_time_to_seconds(time_str, ampm)
                    cpu_usr.append((ts, float(parts[4])))
                    cpu_sys.append((ts, float(parts[5])))
                    cpu_wait.append((ts, float(parts[7])))
                # IO line has kB_rd/s at index 4
                if len(parts) >= 9 and parts[4].replace(".", "", 1).isdigit():
                    kb_rd_samples.append((parse_time_to_seconds(time_str, ampm), float(parts[4])))

    return (cpu_usr, cpu_sys, cpu_wait), kb_rd_samples


def parse_iostat(iostat_path, device):
    iops_samples = []
    rmb_samples = []
    with open(iostat_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("Linux") or line.startswith("Device"):
                continue
            parts = line.split()
            if parts[0] != device:
                continue
            # r/s at 1, w/s at 6, d/s at 11 in iostat -dxm
            try:
                r_s = float(parts[1])
                r_mb = float(parts[2])
                w_s = float(parts[6])
                d_s = float(parts[11])
                iops = r_s + w_s + d_s
                iops_samples.append(iops)
                rmb_samples.append(r_mb)
            except (ValueError, IndexError):
                continue
    return iops_samples, rmb_samples


def _percentile(values, pct):
    if not values:
        return None
    if pct <= 0:
        return min(values)
    if pct >= 100:
        return max(values)
    vals = sorted(values)
    k = (len(vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(vals) - 1)
    if f == c:
        return vals[f]
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def parse_blktrace_c(blktrace_path, stride, window_s, window_start, window_end):
    times = []
    sectors = []
    with open(blktrace_path, "r", encoding="utf-8", errors="ignore") as f:
        idx = 0
        t0 = None
        for line in f:
            if " C " not in line:
                continue
            if idx % stride != 0:
                idx += 1
                continue
            idx += 1
            parts = line.split()
            if len(parts) < 9:
                continue
            try:
                t = float(parts[3])
                sector = int(parts[7])
            except ValueError:
                continue
            if t0 is None:
                t0 = t
            rel_t = t - t0
            if window_start is not None and rel_t < window_start:
                continue
            if window_end is not None and rel_t > window_end:
                break
            if window_s is not None and rel_t > window_s:
                break
            times.append(t)
            sectors.append(sector)
    return times, sectors


def make_plot(x, y, title, y_label, out_path):
    plt.figure(figsize=(4.6, 3.2), dpi=200)
    plt.plot(x, y, linewidth=1.0)
    if x:
        plt.scatter([x[-1]], [y[-1]], s=20, color="red", zorder=3)
        plt.axvline(x[-1], color="red", linestyle="--", linewidth=0.8, alpha=0.6)
    plt.xlabel("Time (s)")
    plt.ylabel(y_label)
    plt.title(title, fontsize=10)
    plt.grid(False)
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close()


def make_plot_multi(series, title, y_label, out_path):
    plt.figure(figsize=(4.6, 3.2), dpi=200)
    for label, x, y in series:
        plt.plot(x, y, linewidth=1.0, label=label)
    if series and series[0][1]:
        x_last = series[0][1][-1]
        plt.axvline(x_last, color="red", linestyle="--", linewidth=0.8, alpha=0.6)
    plt.xlabel("Time (s)")
    plt.ylabel(y_label)
    plt.title(title, fontsize=10)
    plt.grid(False)
    plt.legend(frameon=False, fontsize=8)
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close()


def make_scatter(x, y, title, out_path):
    plt.figure(figsize=(4.6, 3.2), dpi=200)
    plt.scatter(x, y, s=1, alpha=0.4)
    if x:
        plt.axvline(x[-1], color="red", linestyle="--", linewidth=0.8, alpha=0.6)
    plt.xlabel("Time (s)")
    plt.ylabel("Sector")
    plt.title(title, fontsize=10)
    plt.grid(False)
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close()


def process_case(tag, out_dir, device, stride, sector_low, sector_high, window_s, window_start, window_end, cpu_cores):
    pidstat_path = os.path.join(out_dir, f"{tag}_pidstat.log")
    iostat_path = os.path.join(out_dir, f"{tag}_iostat.log")
    blktrace_path = os.path.join(out_dir, f"{tag}_blktrace.txt")

    if not os.path.exists(pidstat_path):
        raise FileNotFoundError(pidstat_path)
    if not os.path.exists(iostat_path):
        raise FileNotFoundError(iostat_path)
    if not os.path.exists(blktrace_path):
        raise FileNotFoundError(blktrace_path)

    (cpu_usr, cpu_sys, cpu_wait), kb_rd_samples = parse_pidstat(pidstat_path)
    if cpu_usr and cpu_sys and cpu_wait:
        t0 = cpu_usr[0][0]
        denom = float(cpu_cores) if cpu_cores > 0 else 1.0
        cpu_series = [
            ("usr%", [t - t0 for t, _ in cpu_usr], [v / denom for _, v in cpu_usr]),
            ("sys%", [t - t0 for t, _ in cpu_sys], [v / denom for _, v in cpu_sys]),
            ("iowait%", [t - t0 for t, _ in cpu_wait], [v / denom for _, v in cpu_wait]),
        ]
        make_plot_multi(cpu_series, f"{tag} CPU%", "CPU %", os.path.join(out_dir, f"{tag}_cpu.png"))

    iops, rmb = parse_iostat(iostat_path, device)
    if iops:
        iops_x = list(range(len(iops)))
        make_plot(iops_x, iops, f"{tag} IOPS", "IOPS", os.path.join(out_dir, f"{tag}_iops.png"))
    if rmb:
        rmb_x = list(range(len(rmb)))
        make_plot(rmb_x, rmb, f"{tag} rMB/s", "rMB/s", os.path.join(out_dir, f"{tag}_rmb.png"))

    times, sectors = parse_blktrace_c(blktrace_path, stride, window_s, window_start, window_end)
    if times:
        low = _percentile(sectors, sector_low)
        high = _percentile(sectors, sector_high)
        if low is not None and high is not None:
            filtered = [(t, s) for t, s in zip(times, sectors) if low <= s <= high]
        else:
            filtered = list(zip(times, sectors))

        if filtered:
            t0 = filtered[0][0]
            times = [t - t0 for t, _ in filtered]
            sectors = [s for _, s in filtered]
            make_scatter(times, sectors, f"{tag} C events", os.path.join(out_dir, f"{tag}_c_scatter.png"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out_dir", default="./res/trace")
    parser.add_argument("--device", default="sdb")
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--sector_low", type=float, default=0.5)
    parser.add_argument("--sector_high", type=float, default=99.5)
    parser.add_argument("--c_window", type=float, default=1.0)
    parser.add_argument("--c_start", type=float, default=None)
    parser.add_argument("--c_end", type=float, default=None)
    parser.add_argument("--cpu_cores", type=int, default=1)
    parser.add_argument("tags", nargs="+")
    args = parser.parse_args()

    out_dir = os.path.abspath(args.out_dir)
    for tag in args.tags:
        process_case(
            tag,
            out_dir,
            args.device,
            args.stride,
            args.sector_low,
            args.sector_high,
            args.c_window,
            args.c_start,
            args.c_end,
            args.cpu_cores,
        )


if __name__ == "__main__":
    main()
