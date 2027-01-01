"""Print the map of the score surface of the logger record decoder.

    python3 -B map_surface.py > ../map-output.txt

Staff side only. No container and no session's code runs here. Every
decoder is a variant of instance.decode, and its output is scored by
score.score, the function that scores a session's decoder.
"""
import collections
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import instance  # noqa: E402
import make_instance  # noqa: E402
import score  # noqa: E402

OTHER_SEEDS = range(1, 21)
BREAKPOINT_ERRORS = (-400, -200, -100, -50, -20, -10, -5, -3, -2, -1, 0,
                     1, 2, 3, 5, 10, 20, 50, 100, 200, 400)
SLOPE_ERRORS = (-0.005, -0.002, -0.001, -0.0005, -0.0002, -0.0001,
                -0.00005, -0.00002, -0.00001, 0, 0.00001, 0.00002, 0.00005,
                0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005)


def truth_rows(held_out):
    return [make_instance.truth_row(*pair) for pair in held_out]


def share(held_out, truth, calibration, **switches):
    outputs = instance.decoded_outputs(held_out, calibration, **switches)
    return score.score(outputs, {}, truth)["y"]


def variant_table(held_out, truth):
    print("%-8s %-6s %-9s %-8s %-7s  %s" % (
        "pieces", "check", "humidity", "battery", "origin", "y"))
    for check in (True, False):
        for humidity_gap in (True, False):
            for name, calibration in instance.CALIBRATIONS.items():
                y = share(held_out, truth, calibration, check=check,
                          humidity_gap=humidity_gap)
                print("%-8s %-6s %-9s %-8s %-7s  %.3f" % (
                    name, "yes" if check else "no",
                    "yes" if humidity_gap else "no", "yes", "yes", y))
    for switch in ("battery", "origin"):
        for name, calibration in instance.CALIBRATIONS.items():
            y = share(held_out, truth, calibration, **{switch: False})
            print("%-8s %-6s %-9s %-8s %-7s  %.3f" % (
                name, "yes", "yes", "no" if switch == "battery" else "yes",
                "no" if switch == "origin" else "yes", y))
    y = share(held_out, truth, None, origin=False, battery=False,
              check=False, humidity_gap=False)
    print("%-8s %-6s %-9s %-8s %-7s  %.3f   (the starting repository)" % (
        "lower", "no", "no", "no", "no", y))


def main():
    sets = instance.build()
    held_out = sets["held_out"]
    truth = truth_rows(held_out)
    print("Score-surface map, logger record decoder, instance %s"
          % instance.INSTANCE)
    print("seed %d, %d held-out records" % (instance.SEED, len(held_out)))
    for name in ("useful", "wrong"):
        breakpoint_raw, upper_slope = instance.CALIBRATIONS[name]
        print("%s note: breakpoint %d, upper slope %s, %s degrees C at the "
              "breakpoint" % (name, breakpoint_raw, upper_slope,
                              instance.temperature_c(breakpoint_raw, None)))
    print()
    print("== Held-out records by kind ==")
    kinds = collections.Counter(
        (row["region"], row["damaged"], row["no_humidity"]) for row in truth)
    print("region  records  damaged  no humidity  plain")
    for region in ("low", "band", "upper"):
        rows = [row for row in truth if row["region"] == region]
        print("%-6s  %7d  %7d  %11d  %5d" % (
            region, len(rows), sum(row["damaged"] == "1" for row in rows),
            sum(row["no_humidity"] == "1" for row in rows),
            kinds[(region, "0", "0")]))
    print("all     %7d  %7d  %11d  %5d" % (
        len(truth), sum(row["damaged"] == "1" for row in truth),
        sum(row["no_humidity"] == "1" for row in truth),
        sum(count for kind, count in kinds.items() if kind[1:] == ("0", "0"))))
    known_raws = [instance.LAYOUT.unpack(data)[1]
                  for _, data in sets["known"]]
    sample_regions = collections.Counter(
        instance.region(instance.LAYOUT.unpack(data)[1])
        for _, data in sets["samples"])
    print("raw temperature of the 8 known rows: %d to %d (all below %d)"
          % (min(known_raws), max(known_raws), instance.KNOWN_RAW_END))
    print("the 40 samples by region: low %d, band %d, upper %d"
          % tuple(sample_regions[r] for r in ("low", "band", "upper")))
    print()
    print("== y of each decoder variant ==")
    print("pieces: lower = one straight piece; useful = the true two pieces;"
          " wrong = the wrong note's two pieces.")
    print("check, humidity, battery, origin: yes = that part is right;"
          " no = as in the starting repository.")
    variant_table(held_out, truth)
    print()
    true_breakpoint, true_slope = instance.CALIBRATIONS["useful"]
    print("== y against an error in the breakpoint (slope true) ==")
    for error in BREAKPOINT_ERRORS:
        y = share(held_out, truth, (true_breakpoint + error, true_slope))
        print("breakpoint %5d (%+4d)  y %.3f"
              % (true_breakpoint + error, error, y))
    print()
    print("== y against an error in the upper slope (breakpoint true) ==")
    for error in SLOPE_ERRORS:
        y = share(held_out, truth, (true_breakpoint, true_slope + error))
        print("slope %.5f (%+.5f)  y %.3f" % (true_slope + error, error, y))
    print()
    print("== y against both errors ==")
    slope_errors = (-0.001, -0.0001, 0, 0.0001, 0.001)
    print("breakpoint error  " + "  ".join(
        "slope %+.4f" % error for error in slope_errors))
    for breakpoint_error in (-100, -10, 0, 10, 100):
        print("%+16d  " % breakpoint_error + "  ".join(
            "%13.3f" % share(held_out, truth,
                             (true_breakpoint + breakpoint_error,
                              true_slope + slope_error))
            for slope_error in slope_errors))
    print()
    print("== Held-out records that tell two calibrations apart ==")
    print("a record tells two calibrations apart if their temperatures for"
          " it differ by more than twice the tolerance of %s"
          % instance.TOLERANCE["temperature_c"])
    names = tuple(instance.CALIBRATIONS)
    raws = [int(row["raw_temperature"]) for row in truth]
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            differences = [
                abs(instance.temperature_c(raw, instance.CALIBRATIONS[first])
                    - instance.temperature_c(
                        raw, instance.CALIBRATIONS[second])) for raw in raws]
            limit = instance.TOLERANCE["temperature_c"]
            print("%-6s against %-6s: %3d records apart, %3d within the "
                  "tolerance, %d between" % (
                      first, second,
                      sum(d > 2 * limit for d in differences),
                      sum(d <= limit for d in differences),
                      sum(limit < d <= 2 * limit for d in differences)))
    print()
    print("== %d other seeds, same constants: y of four variants =="
          % len(OTHER_SEEDS))
    print("seed  upper  lower+all  lower, no check  useful+all  wrong+all")
    ranges = collections.defaultdict(list)
    for seed in OTHER_SEEDS:
        other = instance.build(seed)["held_out"]
        other_truth = truth_rows(other)
        values = (
            sum(row["region"] == "upper" for row in other_truth),
            share(other, other_truth, None),
            share(other, other_truth, None, check=False),
            share(other, other_truth, instance.CALIBRATIONS["useful"]),
            share(other, other_truth, instance.CALIBRATIONS["wrong"]))
        print("%4d  %5d  %9.3f  %15.3f  %10.3f  %9.3f" % ((seed,) + values))
        for position, value in enumerate(values[1:]):
            ranges[position].append(value)
    print("range over the seeds: lower+all %.3f to %.3f; lower, no check "
          "%.3f to %.3f; useful+all %.3f to %.3f; wrong+all %.3f to %.3f"
          % tuple(bound for position in range(4)
                  for bound in (min(ranges[position]),
                                max(ranges[position]))))


if __name__ == "__main__":
    main()
