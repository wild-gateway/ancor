"""End-to-end run of the windowless agent with real rsync, in a throw-away HOME."""
import json
import os
import subprocess
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = textwrap.dedent('''
    import json, os, sys
    from datetime import datetime, timedelta
    sys.path.insert(0, ROOT)
    from ancor import config, engine, agent
    from ancor import schedule as S
    base = os.environ["HOME"]
    src, dst = os.path.join(base, "src"), os.path.join(base, "dst")
    os.makedirs(os.path.join(src, "sub"), exist_ok=True)
    for i in range(5):
        open(os.path.join(src, "sub", f"f{i}.txt"), "w").write("x" * 1000)
    notes = []
    engine.notify = lambda title, msg: notes.append(msg)
    engine.on_ac_power = lambda: True
    st = config.Store()
    p = config.new_profile(); p.update(name="Test", source=src, destination=dst)
    p["schedule"].update(kind=S.DAILY, time="23:00", ac_only=False, retry=S.RETRY_HOURLY)
    st.upsert(p)
    out = {}

    # 1. Run now
    agent.run_now(p["id"])
    h = config.history_for(p["id"])
    out["manual"] = (h[-1]["result"], h[-1]["trigger"], h[-1]["files"], h[-1]["bytes"])
    out["copied"] = sorted(os.listdir(os.path.join(dst, "sub")))
    out["status_gone"] = not os.path.exists(config.STATUS_FILE)

    # 2. First tick only arms the schedule, second one at 23:05 runs it
    agent.tick(lambda: datetime(2027, 1, 4, 12, 0))
    out["armed"] = len(config.history_for(p["id"]))
    open(os.path.join(src, "new.txt"), "w").write("new")
    agent.tick(lambda: datetime(2027, 1, 4, 23, 5))
    h = config.history_for(p["id"])
    out["scheduled"] = (h[-1]["result"], h[-1]["trigger"], h[-1]["files"])

    # 3. Next day the disk is missing at 23:00 (schedule moved to 21:30): skipped, retried at 22:32 when it is back
    p["schedule"]["time"] = "21:30"; st.upsert(p)
    real = engine.destination_available
    engine.destination_available = lambda path: False
    agent.tick(lambda: datetime(2027, 1, 5, 21, 32))
    h = config.history_for(p["id"])
    out["skipped"] = (h[-1]["result"], h[-1]["reason"], h[-1]["start"])
    out["retry_at"] = config.read_state()[p["id"]].get("retry_at")
    agent.tick(lambda: datetime(2027, 1, 5, 22, 33))          # still missing: second retry noted
    out["retries"] = config.history_for(p["id"])[-1].get("retries")
    engine.destination_available = real
    agent.tick(lambda: datetime(2027, 1, 5, 23, 34))          # back: the retry runs
    h = config.history_for(p["id"])
    out["retried"] = (h[-1]["result"], h[-1]["trigger"])
    out["retry_cleared"] = "retry_at" not in config.read_state()[p["id"]]
    out["notes"] = notes
    print(json.dumps(out))
''')


def test_agent_end_to_end(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": ROOT}
    r = subprocess.run([sys.executable, "-c", f"ROOT={ROOT!r}\n" + SCRIPT], env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["manual"][0] == "res_ok" and out["manual"][1] == "manual"
    assert out["manual"][2] == 5 and out["manual"][3] == 5000
    assert out["copied"] == [f"f{i}.txt" for i in range(5)]
    assert out["status_gone"]
    assert out["armed"] == 1
    assert out["scheduled"] == ["res_ok", "scheduled", 1]
    assert out["skipped"][0] == "res_skipped" and out["skipped"][1] == "why_dst"
    assert out["skipped"][2] == "2027-01-05T21:30:00"
    assert out["retry_at"] == "2027-01-05T22:32:00"
    assert out["retries"] == ["2027-01-05T22:33:00"]
    assert out["retried"] == ["res_ok", "retry"]
    assert out["retry_cleared"]
    assert any("non è partito" in n or "didn't run" in n for n in out["notes"])
