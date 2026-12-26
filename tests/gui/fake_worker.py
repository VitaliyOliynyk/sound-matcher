"""Udawany proces roboczy: mówi tym samym protokołem, ale nic nie liczy.

Argumenty: scenariusz, plik z obrazem, nadpisywanie, sama analiza.
"""
import sys
import time

from sound_matcher import protocol
from sound_matcher.events import (Analysis, Cancelled, DriftSpan, Failed, Finished, Log, PieceInfo, Progress, Stage,
                                  Verified)

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")
scenario, target, overwrite, analyze = sys.argv[1:]


def say(event) -> None:
    print(protocol.encode(event), flush=True)


say(protocol.Hello(protocol.PROTOCOL, "test"))
say(Log("„start” zażółć\ndruga linia"))
say(Progress(Stage.SCAN, 0.5))
if scenario == "crash":
    print("coś się wysypało", file=sys.stderr)
    sys.exit(7)
if scenario == "fail":
    say(Failed("Brak dopasowania\nszczegóły"))
    sys.exit(1)
if scenario == "slow":                      # czeka na „cancel” jak prawdziwy proces
    for line in sys.stdin:
        if line.strip() == protocol.CANCEL:
            say(Cancelled())
            sys.exit(130)
if scenario == "deaf":                      # nie reaguje na „cancel”
    time.sleep(60)
weak = 0.1 if scenario == "weak" else 0.9
say(Analysis(1.0, 0, 0.9, 60.0, 58.0, (PieceInfo("src", 0, 30, 1, 31, 1.0, weak), PieceInfo("gap", 30, 32),
                                       PieceInfo("src", 32, 58, 31, 57, -1.0, 0.8))))
if analyze == "1":
    say(Finished("analysis"))
else:
    say(Progress(Stage.MUX, 1.0))
    say(Verified(0.1, 1.2, (DriftSpan(40, 50, 55.0),)))
    say(Finished("encode", f"{target}|{overwrite}"))
