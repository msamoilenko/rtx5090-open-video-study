"""Offline tests: python3 -m unittest discover -s tests. No network, no Vast account, no GPU."""
import contextlib
import csv
import http.client
import io
import json
import os
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_scores as an  # noqa: E402
import make_blind_pack as bp  # noqa: E402
import run_study_v3 as rs  # noqa: E402
import vast_api  # noqa: E402

V3 = ROOT / "benchmarks" / "study-v3-2026-12-21"
V4 = ROOT / "benchmarks" / "study-v4-heldout"
GOOD = {"power_limit_w": 575.0, "memory_total_mib": 32607.0, "h2d_pinned_gbps": 20.0,
        "sage_kernel_ok": True, "hf_probe_mb_s": 45.0}


class Teardown(unittest.TestCase):
    """v3 killed the watchdog first and sent a single DELETE: an outage left the GPU billing."""

    def run_release(self, responses):
        calls, dog = [], mock.Mock()

        def fake(_token, method, _url, *a, **k):
            calls.append(method)
            return responses(method, calls)

        with mock.patch.object(rs, "vast_call", fake), mock.patch.object(rs, "log"), \
                mock.patch.object(rs.time, "sleep"):
            return rs.release_instance("t", 1, None, dog), calls, dog

    def test_outage_keeps_watchdog(self):
        ok, calls, dog = self.run_release(lambda m, c: (0, None))
        self.assertFalse(ok)
        self.assertGreater(calls.count("DELETE"), 10)
        dog.kill.assert_not_called()

    def test_200_without_a_clean_answer_is_not_confirmation(self):
        for body in ({"error": "x"}, {"instances": None, "error": "x"}):
            ok, _, dog = self.run_release(lambda m, c: (200, body))
            self.assertFalse(ok)
            dog.kill.assert_not_called()

    def test_recovers_after_failures_then_disarms(self):
        ok, calls, dog = self.run_release(
            lambda m, c: (500, None) if c.count("DELETE") < 3 else (200, {"instances": None}))
        self.assertTrue(ok)
        self.assertEqual(calls.count("DELETE"), 3)
        dog.kill.assert_called_once()

    def test_network_error_does_not_raise(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            self.assertEqual(rs.vast_call("t", "GET", "https://x.invalid/"), (0, None))

    def test_truncated_body_does_not_raise(self):
        with mock.patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"")):
            self.assertEqual(rs.vast_call("t", "GET", "https://x.invalid/"), (0, None))

    def test_manual_destroy_survives_a_network_error(self):
        ok = lambda body: contextlib.nullcontext(mock.Mock(status=200, read=lambda: json.dumps(body).encode()))
        answers = [urllib.error.URLError("down"), ok({"instances": {"id": 7}}), ok({}), ok({"instances": None})]
        with mock.patch("urllib.request.urlopen", side_effect=answers) as net, mock.patch.object(vast_api.time, "sleep"), \
                mock.patch.object(vast_api, "save_state"), mock.patch.object(vast_api, "load_state", return_value={}), \
                mock.patch.dict("os.environ", {"VAST_API_KEY": "k"}), mock.patch.object(sys, "argv", ["x", "destroy", "7"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            vast_api.main()
        self.assertIn("gone (confirmed)", out.getvalue())
        self.assertEqual(net.call_count, 4)

    def test_error_body_is_not_an_empty_list(self):
        for body in ({"error": "x"}, {"instances": None}, None):
            with mock.patch.object(rs, "vast_call", return_value=(200, body)):
                self.assertIsNone(rs.labelled_instances("t", "lab"))

    def serve(self, state):
        class H(BaseHTTPRequestHandler):
            def reply(self):
                state["seen"].append((self.command, self.path, self.headers["Authorization"]))
                dels = sum(m == "DELETE" for m, *_ in state["seen"])
                gets = sum(m == "GET" for m, *_ in state["seen"])
                if self.path == "/instances/" and state.get("list_down") and dels == 1:
                    self.send_response(503)
                    self.end_headers()
                    return
                if self.path != "/instances/":
                    gone = dels >= 2 and self.path == "/instances/7/"
                    self.send_response(500 if self.command == "DELETE" and dels == 1 else 200)
                    self.end_headers()
                    self.wfile.write(json.dumps({"instances": None if gone else {"id": 7}}).encode())
                    return
                body = {"instances": [] if dels >= state.get("omit_after", 2) or gets <= state.get("late", 0) else [{"id": 7, "label": "mine"}, {"id": 8, "label": "other"}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            do_GET = do_DELETE = reply

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_port}"

    def test_watchdog_waits_retries_and_spares_other_labels(self):
        state = {"seen": [], "late": 3}  # an empty list before the contract shows up proves nothing
        url, t0 = self.serve(state), time.time()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rs, "STUDY_DIR", Path(d)), \
                mock.patch.object(rs.shutil, "which", return_value=None):
            p = rs.spawn_local_watchdog("tok", "mine", 0.5, api0=url, api1=url, retry_sec=0.1)
            self.addCleanup(p.kill)
            self.assertEqual(p.wait(timeout=20), 0)
            self.assertIn("nothing left", (Path(d) / "orchestrator_daemon.log").read_text())
        self.assertGreaterEqual(time.time() - t0, 0.5)
        self.assertEqual([x[1] for x in state["seen"] if x[0] == "DELETE"], ["/instances/7/"] * 2)
        self.assertEqual({x[2] for x in state["seen"]}, {"Bearer tok"})

    def test_watchdog_ignores_a_list_that_omits_a_live_contract(self):
        state = {"seen": [], "omit_after": 1}  # one failed DELETE, then the list goes empty
        url = self.serve(state)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rs, "STUDY_DIR", Path(d)), \
                mock.patch.object(rs.shutil, "which", return_value=None):
            p = rs.spawn_local_watchdog("tok", "mine", 0, api0=url, api1=url, retry_sec=0.1)
            self.addCleanup(p.kill)
            self.assertEqual(p.wait(timeout=20), 0)
        self.assertEqual(sum(x[0] == "DELETE" for x in state["seen"]), 2)

    def test_watchdog_deletes_a_known_id_while_the_listing_is_down(self):
        state = {"seen": [], "list_down": True}  # the listing only comes back after the second DELETE
        url = self.serve(state)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rs, "STUDY_DIR", Path(d)), \
                mock.patch.object(rs.shutil, "which", return_value=None):
            p = rs.spawn_local_watchdog("tok", "mine", 0, api0=url, api1=url, retry_sec=0.1)
            self.addCleanup(p.kill)
            self.assertEqual(p.wait(timeout=5), 0)
        self.assertEqual(sum(x[0] == "DELETE" for x in state["seen"]), 2)

    def test_sweep_ignores_a_list_that_omits_a_live_contract(self):
        lists = iter([[{"id": 101, "label": "x"}]])

        def api(_t, method, url, *a, **k):
            if method == "DELETE":
                return 503, None
            return 200, {"instances": next(lists, []) if "/v1/" in url else {"id": 101}}
        with mock.patch.object(rs, "vast_call", api), mock.patch.object(rs, "log"), mock.patch.object(rs.time, "sleep"):
            self.assertEqual(rs.sweep_label("t", "x", empty_checks=12), (False, True))

    def test_probe_never_reads_a_whole_checkpoint(self):
        src = rs.PREFLIGHT_REMOTE_PY.replace("__NEED_LTX__", "True")
        ns = {"out": {}, "time": time}
        for status in (200, 206):
            r = mock.MagicMock(status=status)
            r.__enter__.return_value = r
            r.read.side_effect = lambda n=None: b"x" * n  # an unbounded read fails here
            with mock.patch("urllib.request.urlopen", return_value=r):
                exec(src[src.index("# Aggregate"):src.index("print(")].replace("26", "10"), ns)
            self.assertEqual((ns["out"]["sources_ok"], r.read.called), (status == 206, status == 206))

    def test_deadman_waits_then_deletes_with_the_container_key(self):
        state = {"seen": []}
        url = self.serve(state)
        body = rs.deadman_script(7, 1, "x").split("<<'PY'\n")[1].split("\nPY\n")[0]
        self.assertIn("https://console.vast.ai/api/v0", body)
        body = body.replace("https://console.vast.ai/api/v0", url)
        t0 = time.time()
        p = subprocess.Popen([sys.executable, "-c", body, "7", "0.5"], stdout=subprocess.PIPE, text=True,
                             env={"CONTAINER_API_KEY": "inner-key"})
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.kill)
        while not state["seen"] and time.time() - t0 < 15:
            time.sleep(0.05)
        self.assertGreaterEqual(time.time() - t0, 0.5)
        self.assertEqual(state["seen"][0], ("DELETE", "/instances/7/", "Bearer inner-key"))
        p.kill()
        out = p.stdout.read()
        self.assertIn("DEADMAN_ARMED", out)
        self.assertNotIn("inner-key", out)

    def test_deadman_without_key_says_so(self):
        body = rs.deadman_script(7, 1, "x").split("<<'PY'\n")[1].split("\nPY\n")[0]
        p = subprocess.run([sys.executable, "-c", body, "7", "0"], capture_output=True, text=True, env={}, timeout=20)
        self.assertEqual((p.returncode, p.stdout.strip()), (3, "DEADMAN_NO_KEY"))


class FakeVast:
    """Stateful stand-in for the API and the rented host; `faults` selects what goes wrong."""

    def __init__(self, tmp, **faults):
        self.tmp, self.f, self.live, self.next, self.lists = tmp, faults, {}, 100, 0
        self.fresh = True
        self.ran, self.events, self.dogs, self.wds, self.restarts, self.copies, self.timeouts = [], [], [], [], 0, [], []

    def call(self, _t, method, url, body=None, timeout=60):
        if url.endswith("/users/current/"):
            return 200, {"credit": 10.0, "ssh_key": ""}
        if url.endswith("/bundles/"):
            offer = {"geolocation": "X, US", "cpu_name": "EPYC", "driver_version": "595.1", "dph_total": 0.6,
                     "storage_cost": 0.1, "inet_down_cost": 0.001}
            return 200, {"offers": [{**offer, "id": n} for n in (1, 2, 3)]}
        if method == "PUT":
            if "reject_put" in self.f:
                return self.f["reject_put"], None
            self.next += 1
            self.live[self.next] = body["label"]
            self.lists = 0
            if self.f.get("term_on_put"):
                signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
            if "lost_put" in self.f:
                return self.f["lost_put"], None
            return 200, {"new_contract": self.next}
        if "/api/v1/" in url:
            self.lists += 1
            if self.f.get("null_list"):
                return 200, {"instances": None}
            if self.f.get("lists_down") and self.next > 100:
                return 503, None
            if "lost_put" in self.f and self.live and self.lists <= self.f.get("late", 3):
                return 200, {"instances": []}  # the contract is not listed yet
            return 200, {"instances": [{"id": i, "label": x} for i, x in self.live.items()]}
        iid = int(url.rstrip("/").rsplit("/", 1)[1])
        if method == "DELETE":
            self.events.append("DELETE")
            if self.f.get("delete_fails"):
                return 503, None
            self.live.pop(iid, None)
            return 200, {}
        inst = {"actual_status": "running", "ssh_host": "h", "ssh_port": 1} if iid in self.live else None
        return 200, {"instances": inst}

    def ssh(self, _h, _p, _k, script, timeout=120, via_stdin=False, kh_file=None):
        out, rc = "", 0
        if "SSH_READY" in script:
            out = "SSH_READY"
        elif "PREFLIGHT_JSON" in script:
            slow = self.f.get("first_host_slow") and self.next == 101
            out = "PREFLIGHT_JSON:" + json.dumps({**GOOD, "h2d_pinned_gbps": 14.46 if slow else 26.0})
        elif "deadman.py" in script:
            out = "DEADMAN_ARMED"
            if "selftest" in script:
                self.events.append("selftest")
        elif "PREFLIGHT_COMFY_UP" in script:
            out = "PREFLIGHT_COMFY_UP"
        elif "workflows.tar" in script:
            out = str(self.n_runs)
        elif "SHA256_VERIFIED" in script:
            out = "SHA256_VERIFIED_FILES"
        elif "COMFY_UP" in script:
            self.restarts += 1
            self.fresh = not self.f.get("stale_process")
            if self.restarts in self.f.get("restart_drops", ()):
                return subprocess.CompletedProcess([], 255, "", "connection reset")
            sage = "--use-sage-attention" in script and not self.f.get("wrong_backend")
            out = f"COMFY_UP\nBACKEND Using {'sage' if sage else 'pytorch'} attention"
        elif "run_one_v3.py" in script:
            label = script.split()[3]
            self.ran.append(label)
            self.timeouts.append(int(script.split()[5]))
            rc = self.f.get("run_rc", {}).get((label, self.ran.count(label)), 0)
        return subprocess.CompletedProcess([], rc, out, "")

    def fetch(self, _h, _p, _k, label, clips, res, kh=None, tries=3):
        self.copies.append(label)
        if self.copies.count(label) <= self.f.get("copy_fails", {}).get(label, 0):
            return None
        cached, self.fresh = [] if self.fresh else ["1"], False
        return ({"wall_sec": 20.0, "status_str": "success", "ws_cached_nodes": cached,
                 "phase_buckets_sec": {"text_encoder_sec": 1.0}}, clips / f"{label}_00001_.mp4")

    def watchdog(self, _t, label, secs, **k):
        dog = mock.Mock()
        self.dogs.append(dog)
        self.wds.append((dict(self.live), secs))  # contracts alive when the watchdog was armed
        return dog


class FullFlow(unittest.TestCase):
    """main() end to end with injected faults; the paid run must not be the first rehearsal."""

    def cfg(self):
        cfg = json.loads((V4 / "prompts.json").read_text())
        cfg["scenes"] = [s for s in cfg["scenes"] if s["id"] in ("h07_origami", "h09_jump")]
        cfg["models"] = cfg["attention_ab"]["models"] = ["ltx25", "wan14b_lightning"]
        return cfg

    def test_attention_only_study(self):
        cfg = json.loads((ROOT / "benchmarks/attention-ab-2026-12-22/prompts.json").read_text())
        with mock.patch.object(self, "cfg", lambda: cfg):
            v, code, rows = self.go()
        self.assertEqual((code, len(rows), {r["phase"] for r in rows}, v.live), (0, 16, {"ab"}, {}))
        v.run.assert_not_called()  # nothing to rate, so no blind pack
        self.assertEqual(an.attention_ab(rows, cfg)["ltx25"], ([20.0, 20.0], [20.0, 20.0]))

    def test_restart_that_kept_the_old_process_is_not_cold(self):
        _, _, rows = self.go(stale_process=True)
        self.assertNotIn("cold", {r["regime"] for r in rows})

    def test_unusable_instance_list_stops_before_renting(self):
        v, code, _ = self.go(null_list=True)
        self.assertIn("Cannot list", str(code))
        self.assertEqual(v.next, 100)

    def go(self, **faults):
        tmp, cfg = Path(self.enterContext(tempfile.TemporaryDirectory())), self.cfg()
        (tmp / "prompts.json").write_text(json.dumps(cfg))
        v, code = FakeVast(tmp, **faults), 0
        v.n_runs = len(rs.build_schedule(cfg))
        handlers = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
        with mock.patch.multiple(rs, vast_call=v.call, ssh_cmd=v.ssh, scp_to=mock.Mock(), fetch_run=v.fetch,
                                 spawn_local_watchdog=v.watchdog, RECEIPTS_DIR=tmp / "receipts",
                                 verify_clip_sanity=lambda p, *_: (True, "ok"), log=mock.Mock(), STUDY_DIR=tmp), \
                mock.patch.object(rs.time, "sleep"), mock.patch.object(rs.subprocess, "run") as v.run, \
                mock.patch.object(sys, "argv", ["x", "--study-dir", str(tmp), "--max-usd", "3"]), \
                mock.patch.dict("os.environ", {"LTX_CONFIRM_LICENSE": "1", "VAST_API_KEY": "k"}):
            try:
                rs.main()
            except BaseException as e:
                code = e
            finally:
                for s, h in handlers.items():
                    signal.signal(s, h)
        rows = an.load(tmp / "results.csv") if (tmp / "results.csv").exists() else []
        return v, code, rows

    def test_happy_path(self):
        v, code, rows = self.go()
        self.assertEqual((code, len(rows), v.live), (0, v.n_runs, {}))
        self.assertEqual(v.wds[0][0], {}, "watchdog must be armed before the rent request")
        v.dogs[0].kill.assert_called()
        self.assertEqual(v.events[0], "selftest", "self-test only after everything was copied")
        ab = [r["attention"] for r in rows if r["phase"] == "ab" and r["regime"] != "cold" and r["model"] == "ltx25"]
        self.assertEqual(ab, ["sageattention", "pytorch_sdpa", "pytorch_sdpa", "sageattention"])

    def test_lost_creation_response_is_swept(self):
        for status in (0, 408, 503):
            v, code, rows = self.go(lost_put=status)
            self.assertIsInstance(code, SystemExit)
            self.assertEqual((v.live, rows, v.next, len(v.dogs)), ({}, [], 101, 1))
            v.dogs[0].kill.assert_called()

    def test_signal_during_the_rent_request_is_swept(self):
        v, code, _ = self.go(lost_put=0, term_on_put=True, late=5)
        self.assertEqual((code.code, v.live, v.next), (128 + signal.SIGTERM, {}, 101))

    def test_clear_refusal_moves_to_the_next_offer(self):
        v, code, _ = self.go(reject_put=404)
        self.assertIn("Could not find", str(code))
        self.assertEqual((len(v.dogs), all(d.kill.called for d in v.dogs)), (3, True))

    def test_contract_listed_after_the_sweep_is_still_watched(self):
        v, code, _ = self.go(lost_put=0, late=10**6)
        self.assertEqual((code.code, len(v.dogs), v.wds[-1][1]), (3, 2, 0))
        v.dogs[-1].kill.assert_not_called()

    def test_ambiguous_rent_with_listing_down_exits_3(self):
        v, code, _ = self.go(lost_put=0, lists_down=True)
        self.assertEqual(code.code, 3)
        v.dogs[-1].kill.assert_not_called()

    def test_receipt_failure_does_not_stop_the_teardown(self):
        real = Path.write_text

        def write(path, text, *a, **k):
            if path.name.startswith("state_") and "destroyed_utc" in text:
                raise OSError("disk full")
            return real(path, text, *a, **k)
        with mock.patch.object(Path, "write_text", write):
            v, code, rows = self.go()
        self.assertEqual((code, len(rows), v.live), (0, v.n_runs, {}))

    def test_rejected_host_spends_from_the_same_budget(self):
        v, code, rows = self.go(first_host_slow=True)
        self.assertEqual((code, len(rows), v.next, v.live), (0, v.n_runs, 102, {}))
        self.assertLess(v.wds[1][1], v.wds[0][1])

    def test_unconfirmed_teardown_exits_nonzero_with_watchdog_armed(self):
        v, code, _ = self.go(delete_fails=True)
        self.assertEqual(code.code, 3)
        self.assertTrue(v.live)
        v.dogs[-1].kill.assert_not_called()

    def test_copy_failure_gets_a_last_chance_before_teardown(self):
        x = "v4_ltx25_h07_origami_s4207"
        v, code, rows = self.go(copy_fails={x: 1})
        self.assertEqual((code, {r["status"] for r in rows}, v.events[0]), (0, {"success"}, "selftest"))
        v, code, rows = self.go(copy_fails={x: 9})
        self.assertEqual((code, [r["label"] for r in rows if r["status"] == "copy_failed"]), (0, [x]))
        self.assertNotIn("selftest", v.events, "the self-test would destroy a clip that is still there")

    def test_clip_finished_before_the_connection_dropped_is_not_paid_twice(self):
        x = "v4_ltx25_h07_origami_s4207"
        v, _, rows = self.go(run_rc={(x, 1): 255})
        self.assertEqual((v.ran.count(x), rows[0]["status"]), (1, "success"))

    def test_restart_survives_one_dropped_connection(self):
        v, code, rows = self.go(restart_drops=(1,))
        self.assertEqual((code, len(rows)), (0, v.n_runs))
        v, code, rows = self.go(restart_drops=(1, 2))
        self.assertIn("restart failed", str(code))
        self.assertEqual(v.live, {})

    def test_three_failures_stop_but_keep_what_was_recovered(self):
        ran = [x["label"] for x in rs.build_schedule(self.cfg())]
        v, code, rows = self.go(run_rc={(x, 1): 4 for x in ran[1:4]})
        self.assertIn("three runs in a row", str(code))
        self.assertEqual((len(rows), v.live), (4, {}))
        self.assertIn("prepare", v.run.call_args.args[0])

    def test_no_generation_runs_into_the_recovery_window(self):
        v, _, _ = self.go()
        first = next(t for t in v.timeouts)
        self.assertLessEqual(first, v.wds[0][1] - rs.RECOVERY_SEC)
        with mock.patch.object(rs, "RECOVERY_SEC", 10**6):
            v, code, _ = self.go()
        self.assertEqual((code, v.ran), (0, []))

    def test_transport_error_is_retried_but_model_failure_is_a_result(self):
        x = "v4_ltx25_h07_origami_s4207"
        v, _, rows = self.go(run_rc={(x, 1): 255}, copy_fails={x: 1})
        self.assertEqual((v.ran.count(x), rows[0]["status"]), (2, "success"))
        v, _, rows = self.go(run_rc={(x, 1): 4})
        self.assertEqual((v.ran.count(x), {r["label"]: r["status"] for r in rows}[x]), (1, "generation_failed"))

    def test_wrong_backend_stops_the_session(self):
        v, code, rows = self.go(wrong_backend=True)
        self.assertIn("another backend", str(code))
        self.assertEqual((rows, v.live), ([], {}))


class RealTransfer(unittest.TestCase):
    """fetch_run and dl.sh themselves, with fake `ssh`, `wget` and `mv` first in PATH."""

    def setUp(self):
        self.d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for x in ("bin", "host/out", "host/res", "clips", "res"):
            (self.d / x).mkdir(parents=True)
        self.enterContext(mock.patch.dict("os.environ", {"PATH": f"{self.d}/bin:{os.environ['PATH']}"}))

    def tool(self, name, body):
        (self.d / "bin" / name).write_text("#!/bin/bash\n" + body)
        (self.d / "bin" / name).chmod(0o755)

    def fetch(self, csv=True, status="success", keep=None, **result):
        out, res = self.d / "host/out", self.d / "host/res"
        (out / "a_00001_.mp4").write_bytes(b"clip" * 5000)
        (res / "a.json").write_text(json.dumps(
            {"status_str": status, "wall_sec": 20.0, "output_files": ["/x/a_00001_.mp4"], **result}))
        if csv:
            (res / "vram_a.csv").write_text("1")
        self.tool("ssh", 'cmd="${@: -1}"; cmd="${cmd//\\/opt\\/workspace-internal\\/ComfyUI\\/output\\/video/' + str(out).replace("/", "\\/")
                  + '}"; cmd="${cmd//\\/root\\/bench\\/results/' + str(res).replace("/", "\\/") + '}"; bash -c "$cmd"'
                  + (f" | head -c {keep}" if keep else "") + "\n")
        with mock.patch.object(rs.time, "sleep"), mock.patch.object(rs, "log"):
            return rs.fetch_run("h", 1, None, "a", self.d / "clips", self.d / "res")

    def test_complete_run(self):
        rj, clip = self.fetch()
        self.assertEqual((clip.read_bytes(), (self.d / "res/vram_a.csv").exists()), (b"clip" * 5000, True))

    def test_missing_telemetry_does_not_cost_the_clip(self):
        self.assertTrue(self.fetch(csv=False)[1].exists())

    def test_cut_stream_and_failed_run_are_not_a_copy(self):
        self.assertIsNone(self.fetch(keep=6000))
        self.assertIsNone(self.fetch(status="error"))
        self.assertEqual(list((self.d / "clips").iterdir()), [])

    def test_malformed_result_is_not_a_copy(self):
        for bad in ({"wall_sec": float("nan")}, {"wall_sec": -1}, {"wall_sec": 0}, {"wall_sec": float("inf")},
                    {"wall_sec": "20"}, {"wall_sec": None}, {"output_files": ["/x/a.json"]}, {"output_files": None}, {"output_files": [1]}):
            with self.subTest(bad):
                self.assertIsNone(self.fetch(**bad))
        self.assertEqual(list((self.d / "clips").iterdir()), [])

    def archive(self, members, mode="w"):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode=mode) as tar:
            for name, size in members:
                info = tarfile.TarInfo(name)
                info.size = size
                tar.addfile(info, io.BytesIO(b"x" * size))
        buf.seek(0)
        return buf

    def test_only_the_expected_files_are_read(self):
        ok = [("a.json", 5), ("vram_a.csv", 0), ("a_00001_.mp4", 1500)]
        for fmt in (tarfile.USTAR_FORMAT, tarfile.GNU_FORMAT, tarfile.PAX_FORMAT):
            with mock.patch.object(tarfile.TarFile, "format", fmt):
                extra = "x" * (99 if fmt == tarfile.USTAR_FORMAT else 150)  # 150 needs an extension header
                got = rs.read_run_tar(self.archive([(extra, 700), *ok]), "a")
            self.assertEqual({n: len(b) for n, b in got.items()}, dict(ok))
        for name in ("../a.json", "/etc/a.json", "b.json", "a_x.sh", "x/a_00001_.mp4"):
            with self.subTest(name):
                self.assertEqual(rs.read_run_tar(self.archive([(name, 5)]), "a"), {})

    def test_hostile_headers_are_refused(self):
        good = self.archive([("a.json", 5)]).getvalue()
        edit = lambda at, new: io.BytesIO(good[:at] + new + good[at + len(new):])
        for name, buf in (("negative size", edit(124, b"\xff" * 12)), ("minus sign", edit(124, b"-0000001000\0")),
                          ("beyond the data", edit(124, b"77777777777\0")), ("blank size", edit(124, b"\0" * 12)),
                          ("not a tar", edit(257, b"zzzzz")), ("compressed", self.archive([("a.json", 5)], "w:gz")),
                          ("cut", io.BytesIO(good[:514]))):
            with self.subTest(name), self.assertRaises(ValueError):
                rs.read_run_tar(io.BytesIO(buf.getvalue().ljust(512, b"z")) if name == "compressed" else buf, "a")
        for kind in b"1", b"2", b"5", b"x", b"g", b"L", b"K", b"S":  # links, folders and extensions carry no clip
            self.assertEqual(rs.read_run_tar(edit(156, kind), "a"), {})

    def test_oversized_stream_is_cut_at_the_cap(self):
        # Finite on purpose: with the cap removed, an endless stream filled the disk (2026-12-22).
        self.tool("ssh", "exec head -c 8000000 /dev/zero\n")
        t0 = time.time()
        with mock.patch.object(rs, "MAX_FETCH_BYTES", 1 << 20), mock.patch.object(rs.time, "sleep"), \
                mock.patch.object(rs, "log") as log:
            self.assertIsNone(rs.fetch_run("h", 1, None, "a", self.d / "clips", self.d / "res", tries=1))
        self.assertLess(time.time() - t0, 10)
        self.assertIn("CalledProcessError", log.call_args.args[0])

    def test_ssh_output_is_capped_and_normal_commands_still_work(self):
        self.tool("ssh", 'cat; echo "to stderr" >&2; exit 7\n')
        r = rs.ssh_cmd("h", 1, None, "olá", via_stdin=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (7, "olá", "to stderr\n"))
        self.tool("ssh", "head -c 3000000 /dev/zero\n")
        with mock.patch.object(rs, "MAX_OUTPUT_BYTES", 1 << 20):
            r = rs.ssh_cmd("h", 1, None, "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertLessEqual(len(r.stdout), 1 << 20)
        self.tool("ssh", "exec sleep 5\n")
        self.assertEqual(rs.ssh_cmd("h", 1, None, "x", timeout=0.3).returncode, 124)

    def test_dl_reports_download_and_rename_failures(self):
        script = (ROOT / "scripts/remote/dl.sh").read_text().replace("/root/bench", f"{self.d}/b").replace(
            "/opt/workspace-internal", f"{self.d}/w")
        wget = 'while [ $# -gt 0 ]; do [ "$1" = -O ] && echo x > "$2"; shift; done\n'
        for name, w, mv, want in (("ok", wget, None, 0), ("wget", wget + "exit 4\n", None, 1), ("mv", wget, "exit 42\n", 1)):
            with self.subTest(name):
                self.tool("wget", w)
                self.tool("mv", mv or 'exec /bin/mv "$@"\n')
                r = subprocess.run(["bash", "-c", script], env={**os.environ, "DL_MODELS": "wan5b"}, capture_output=True)
                self.assertEqual(r.returncode, want)
                subprocess.run(["rm", "-rf", f"{self.d}/w", f"{self.d}/b"], check=True)


class Gate(unittest.TestCase):
    def test_boundary_passes(self):
        self.assertIsNone(rs.preflight_rejection(GOOD))

    def test_each_criterion_rejects(self):
        # 14.46 GB/s is the New York host that v3 accepted.
        for k, v in {"power_limit_w": 574.9, "memory_total_mib": 24576.0, "h2d_pinned_gbps": 14.46,
                     "sage_kernel_ok": False, "hf_probe_mb_s": 44.9}.items():
            self.assertIsNotNone(rs.preflight_rejection({**GOOD, k: v}), k)
            self.assertIsNotNone(rs.preflight_rejection({**GOOD, k: None}), k)
            if k != "sage_kernel_ok":
                self.assertIsNotNone(rs.preflight_rejection({**GOOD, k: float("nan")}), k)
        self.assertIsNotNone(rs.preflight_rejection({}))
        self.assertIsNotNone(rs.preflight_rejection({**GOOD, "sources_ok": False}))

    def test_v3_production_host_passes(self):
        self.assertIsNone(rs.preflight_rejection(json.loads((V3 / "host_preflight.json").read_text())))


class Schedule(unittest.TestCase):
    def test_v3_workflows_are_reproduced(self):
        cfg = json.loads((V3 / "prompts.json").read_text())
        prompts = {s["id"]: s["prompt"] for s in cfg["scenes"]}
        plan = rs.build_schedule(cfg)
        self.assertEqual(len(plan), 48)
        for x in plan:
            base = rs.BASE_WF_DIR / next(m["base_wf"] for m in rs.MODELS if m["key"] == x["model"])
            wf = rs.build_workflow(x["model"], base, prompts[x["scene"]], x["seed"], x["label"])
            self.assertEqual(wf, json.loads((V3 / "final" / f"{x['label']}.json").read_text()))

    def test_v4_matrix(self):
        plan = rs.build_schedule(json.loads((V4 / "prompts.json").read_text()))
        main, ab = ([x for x in plan if x["phase"] == p] for p in ("main", "ab"))
        self.assertEqual((len(main), len(ab)), (60, 24))
        self.assertEqual(plan[:60], main)
        self.assertEqual(len({x["label"] for x in plan}), 84)
        self.assertEqual({x["attention"] for x in main}, {"sage"})
        self.assertEqual(len({(x["scene"], x["seed"]) for x in main}), 20)
        self.assertEqual([x["attention"] for x in ab[:8]], ["sage"] * 2 + ["sdpa"] * 4 + ["sage"] * 2)
        cat = {s["id"]: s["category"] for s in json.loads((V4 / "prompts.json").read_text())["scenes"]}
        self.assertEqual(len({cat[x["scene"]] for x in main[:5]}), 5)
        self.assertTrue(all(x["restart_comfy"] == (x["regime"] == "cold") for x in plan))

    def test_unknown_checkpoint_is_refused(self):
        with self.assertRaises(SystemExit):
            rs.required_checkpoints([{"1": {"inputs": {"n": "nope.safetensors"}}}], [])

    def test_observed_regime(self):
        self.assertEqual(rs.observed_regime("warm_same_prompt", 0.59, 8), "warm_new_prompt")
        self.assertEqual(rs.observed_regime("warm_same_prompt", 0.0, 10), "warm_same_prompt")
        self.assertEqual(rs.observed_regime("warm_new_prompt", 3.0, 0), "cold")

    def test_study_with_results_is_never_rerun(self):
        with mock.patch.object(sys, "argv", ["x", "--study-dir", str(V3)]), \
                mock.patch.dict("os.environ", {"LTX_CONFIRM_LICENSE": "1", "VAST_API_KEY": "unused"}), \
                mock.patch.object(rs, "vast_call", return_value=(0, None)) as call, \
                self.assertRaisesRegex(SystemExit, "already holds results.csv"):
            rs.main()
        call.assert_not_called()


class Scorecard(unittest.TestCase):
    """v3's `score` accepted a 5-row card and overwrote the published CSV."""

    def setUp(self):
        self.ids = json.loads((V3 / "blind_eval" / ".sealed_key.json").read_text())
        self.lines = (V3 / "blind_scorecard_raw.csv").read_text().splitlines()

    def read(self, lines):
        with tempfile.NamedTemporaryFile("w", suffix=".csv") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            return bp.read_scorecard(Path(f.name), self.ids)

    def test_complete_card_passes(self):
        self.assertEqual(len(self.read(self.lines)), 43)

    def test_bad_cards_are_rejected(self):
        first = self.lines[1].split(",")
        blank, high = (",".join([*first[:3], v, *first[4:]]) for v in ("", "3"))
        for name, card in {
            "empty": self.lines[:1], "truncated": self.lines[:6], "one missing": self.lines[:-1],
            "duplicate": self.lines + [self.lines[1]], "unknown": self.lines + ["zz,s,1,2,2,"],
            "blank": [self.lines[0], blank, *self.lines[2:]], "range": [self.lines[0], high, *self.lines[2:]],
        }.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                self.read(card)

    def test_scores_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            study = Path(d)
            (study / "blind_key.json").write_text(json.dumps(self.ids))
            with contextlib.redirect_stdout(io.StringIO()):
                bp.cmd_score(study, V3 / "blind_scorecard_raw.csv", "a")
            self.assertEqual(len(an.load(study / "blind_scores_a.csv")), 43)
            with self.assertRaises(SystemExit):
                bp.cmd_score(study, V3 / "blind_scorecard_raw.csv", "a")

    def test_prepare_keeps_an_existing_key(self):
        with self.assertRaises(SystemExit):
            bp.cmd_prepare(V3)


class BlindPack(unittest.TestCase):
    def prepare(self, looks, sizes):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (d / "clips").mkdir()
        (d / "prompts.json").write_text(json.dumps({"study_id": "t", "scenes": [{"id": "s", "prompt": "p"}]}))
        runs = [{"label": m, "model": m, "scene": "s", "seed": 1, "regime": "cold", "wall_sec": 1, "cost_usd": 1,
                 "status": "success", "clip_filename": f"{m}.mp4"} for m in "ab"]
        (d / "runs_manifest.json").write_text(json.dumps(runs))
        for m in "ab":
            (d / "clips" / f"{m}.mp4").write_text(m)
        seen = iter(zip(looks, sizes))

        def probe(path):
            look, size = next(seen) if path.parent.name == "blind_eval" else ("src", 1)
            return {"width": 1280, "height": 704, "frames": 121, "has_audio": False, "extra_tags": [],
                    "look": look, "size_bytes": size}
        with mock.patch.multiple(bp, probe_clip=probe, normalize_blind_clip=mock.Mock()), \
                contextlib.redirect_stdout(io.StringIO()):
            bp.cmd_prepare(d)
        return d

    def test_uniform_files_pass_and_the_key_hash_is_saved(self):
        d = self.prepare("xx", (1000, 1050))
        want = bp.hashlib.sha256((d / "blind_key.json").read_bytes()).hexdigest()
        self.assertEqual((d / "blind_key.sha256").read_text().strip(), want)

    def test_files_that_give_the_model_away_are_refused(self):
        for looks, sizes in (("xy", (1000, 1000)), ("xx", (1000, 1051))):
            with self.assertRaisesRegex(SystemExit, "told apart"):
                self.prepare(looks, sizes)


class PublishedNumbers(unittest.TestCase):
    """The v3 tables must be recomputable from the CSVs."""

    def test_v3(self):
        s = an.summarize(an.load(V3 / "results.csv"), an.load(V3 / "blind_scores_unblinded.csv"), "ltx25")
        want = {"ltx25": (11, 12, 26.3, 22.8, 0.0052), "wan14b_lightning": (5, 12, 151.2, 151.0, 0.0651),
                "hunyuan15": (5, 7, 760.0, 759.2, 0.1909), "wan5b": (0, 12, 110.9, 110.7, None)}
        for m, (k, n, tp, ts, cost) in want.items():
            x = s["models"][m]
            self.assertEqual((x["k"], x["n"], round(x["t_warm_prompt"], 1), round(x["t_warm_seed"], 1)), (k, n, tp, ts))
            self.assertEqual(x["cost_per_usable"] and round(x["cost_per_usable"], 4), cost)
        self.assertEqual({m: round(x["p"], 3) for m, x in s["pairs"].items()},
                         {"wan5b": 0.001, "wan14b_lightning": 0.07, "hunyuan15": 1.0})
        self.assertEqual(s["pairs"]["wan5b"]["p_scene"], 0.125)

    def test_decision_follows_the_protocol(self):
        cfg = json.loads((V4 / "prompts.json").read_text())["analysis"]
        pair = lambda b, c, n=20: {"pairs": n, "b": b, "c": c, "p": an.exact_two_sided(b, c)}
        def d(p, s, k=0.8):
            return an.decision(cfg, {"pairs": {"wan14b_lightning": p, "wan5b": s}}, 20, k)[0]
        for k in (None, -0.8, 0.39):
            lines, shown = an.decision(cfg, {"pairs": {"wan14b_lightning": pair(10, 1)}}, 20, k)
            self.assertEqual((lines[0][:8], shown), ("WITHHELD", []))
        self.assertEqual(an.decision(cfg, {"pairs": {"wan14b_lightning": pair(5, 3), "wan5b": pair(15, 0)}}, 20, 0.4)[1],
                         ["wan14b_lightning"], "the secondary p stays hidden")
        self.assertEqual(len(d(pair(10, 1), pair(15, 0))), 2)
        self.assertIn("NOT SEPARATED", d(pair(5, 3), pair(15, 0))[-1])
        self.assertEqual(len(d(pair(5, 3), pair(15, 0))), 1)
        self.assertIn("INCONCLUSIVE", d(pair(8, 0, 8), pair(15, 0))[0])
        self.assertTrue(d(pair(1, 10), pair(1, 1))[0].startswith("wan14b_lightning"))

    def test_cards_must_match_the_study(self):
        prompts = {"scenes": [{"id": "s", "seed": 1}, {"id": "t", "seed": 2}]}
        row = lambda m, sc, sd, **k: {"model": m, "scene": sc, "seed": sd, "status": "success", "blind_id": m + sc,
                                         "subject_ok": "1", "motion": "2", "camera": "1", **k}
        res = [row("a", "s", "1"), row("a", "t", "2"), row("b", "s", "1", status="generation_failed")]
        card = res[:2]
        an.check_cards(res, [card, [card[0], {**card[1], "motion": "1"}]], prompts)
        for name, cards in (("same card twice", [card, card]), ("blank", [[card[0], {**card[1], "motion": ""}]])):
            with self.subTest(name), self.assertRaises(SystemExit):
                an.check_cards(res, cards, prompts)
        for name, r, c in (("empty", res, [[]]), ("no clips", res[2:], [[]]), ("missing", res, [card[:1]]),
                           ("duplicate", res, [card + card[:1]]), ("invented", res, [card + [row("a", "z", "9")]]),
                           ("repeated run", res + res[:1], [card + card[:1]]),
                           ("foreign scene", res + [row("a", "z", "9")], [card + [row("a", "z", "9")]]),
                           ("other ids", res, [card, [{**x, "blind_id": "q" + x["scene"]} for x in card]])):
            with self.subTest(name), self.assertRaises(SystemExit):
                an.check_cards(r, c, prompts)

    def test_attention_ab_needs_every_block_valid(self):
        prompts = json.loads((V4 / "prompts.json").read_text())
        prompts["attention_ab"]["models"] = ["ltx25"]
        rows = [{"label": x["label"], "phase": "ab", "model": x["model"], "status": "success", "regime": x["regime"], "wall_sec": "20" if x["attention"] == "sage" else "30",
                 "attention": {"sage": "sageattention", "sdpa": "pytorch_sdpa"}[x["attention"]]}
                for x in rs.build_schedule(prompts) if x["phase"] == "ab"]
        self.assertEqual(an.attention_ab(rows, prompts), {"ltx25": ([20.0, 20.0], [30.0, 30.0])})
        bad = lambda i, **k: [{**r, **k} if n == i else r for n, r in enumerate(rows)]
        for name, r in (("failed warm-up", bad(0, status="generation_failed")), ("timed run went cold", bad(3, regime="cold")),
                        ("other backend", bad(3, attention="sageattention")), ("missing", rows[:-1]),
                        ("other phase", bad(3, phase="main")), ("other model", bad(3, model="wan5b")),
                        ("duplicate instead of a block", rows[:-1] + [rows[1]])):
            with self.subTest(name):
                self.assertEqual(an.attention_ab(r, prompts), {"ltx25": None})

    def test_failed_generation_counts_against_the_model(self):
        res = [{"model": "a", "scene": "s", "seed": "1", "status": "generation_failed", "regime": "cold"}]
        ok = {"scene": "s", "seed": "1", "subject_ok": "1", "motion": "2", "camera": "1"}
        other = {**ok, "scene": "t", "model": "a"}
        s = an.summarize(res, [other, {**ok, "model": "ltx25"}], "ltx25", 1)
        self.assertEqual((s["models"]["a"]["k"], s["models"]["a"]["n"], s["pairs"]["a"]["b"]), (1, 2, 1))

    def test_kappa(self):
        self.assertIsNone(an.kappa([], []))
        self.assertIsNone(an.kappa([1, 1], [1, 1]))
        self.assertEqual(an.kappa([1, 0, 1, 0], [1, 0, 1, 0]), 1.0)
        self.assertEqual(an.kappa([1, 1, 0, 0], [1, 0, 1, 0]), 0.0)


class H3Update(unittest.TestCase):
    STUDY = ROOT / "benchmarks" / "update-2026-12-h3"

    def setUp(self):
        self.cfg = json.loads((self.STUDY / "prompts.json").read_text())
        self.plan = rs.build_schedule(self.cfg)

    def graph(self, key):
        base = next(m["base_wf"] for m in rs.MODELS if m["key"] == key)
        return rs.build_workflow(key, rs.BASE_WF_DIR / base, "a prompt", 42, "lbl")

    def test_same_prompts_and_seeds_as_v3_for_every_model(self):
        v3 = json.loads((ROOT / "benchmarks/study-v3-2026-12-21/prompts.json").read_text())
        want = {(s["id"], sd, s["prompt"]) for s in v3["scenes"] for sd in v3["seeds"]}
        self.assertEqual({(s["id"], s["seed"], s["prompt"]) for s in self.cfg["scenes"]}, want)
        for mk in ("ltx25", "minimax_h3_turbo", "minimax_h3"):
            self.assertEqual(sorted((x["scene"], x["seed"]) for x in self.plan if x["model"] == mk),
                             sorted(w[:2] for w in want))
        self.assertEqual(len({x["label"] for x in self.plan}), 36)
        self.assertEqual({x["attention"] for x in self.plan}, {"sage"})

    def test_graphs_match_the_comfyui_version_we_rent(self):
        info = json.loads((ROOT / "docs/reference/object_info_comfyui_v0.49.0.json").read_text())
        for key, steps, model in (("minimax_h3", 20, "140:127"), ("minimax_h3_turbo", 8, "140:134")):
            g = self.graph(key)
            self.assertEqual(g["140:124"]["inputs"]["steps"], steps)
            self.assertEqual({g[n]["inputs"]["model"][0] for n in ("140:124", "140:126")}, {model})
            self.assertEqual((g["140:131"]["inputs"]["prompt"], g["140:129"]["inputs"]["noise_seed"]), ("a prompt", 42))
            for nid, node in g.items():
                spec = info[node["class_type"]]["input"]
                known = {**spec.get("required", {}), **spec.get("optional", {})}
                self.assertLessEqual(set(node["inputs"]), set(known), nid)
                self.assertLessEqual(set(spec.get("required", {})), set(node["inputs"]), nid)
                for name, v in node["inputs"].items():
                    if isinstance(v, list):
                        self.assertIn(v[0], g, f"{nid}.{name} points at a removed node")

    def test_excluded_countries(self):
        out = rs.excluded_countries(["ltx25", "minimax_h3"])
        for cc in ("US", "PR", "DE", "FR", "GB", "KR", "CN"):
            self.assertIn(cc, out)
        for cc in ("CA", "NO", "BR"):
            self.assertNotIn(cc, out)
        self.assertEqual(rs.excluded_countries(["ltx25"]), {"CN"})

    def test_offers_without_a_country_are_refused_for_h3(self):
        def offer(i, geo):
            return {"id": i, "geolocation": geo, "driver_version": "595.1", "cpu_name": "AMD", "dph_total": 0.6,
                    "storage_cost": 0.1, "inet_down_cost": 0.0, "inet_up_cost": 0.0}
        answer = {"offers": [offer(1, "Alberta, CA"), offer(2, "Ohio, US"), offer(3, None), offer(4, "Puerto Rico, PR"),
                             offer(5, "Ohio, USA"), offer(6, "Ohio, United States"), offer(7, "Ohio, ??")]}
        with mock.patch.object(rs, "vast_call", return_value=(200, answer)):
            got = rs.pick_offers("t", 3.0, 80, 1.0, rs.excluded_countries(["minimax_h3"]))
        self.assertEqual([r[3]["id"] for r in got], [1])


class LivingGuide(unittest.TestCase):
    """The judge page and the headline table repeat numbers that live in CSVs."""

    def mean_cost(self, path, model):
        with open(ROOT / path, encoding="utf-8") as f:
            v = [float(r["cost_usd"]) for r in csv.DictReader(f) if r["model"] == model and r["regime"] == "warm_new_prompt"]
        return round(sum(v) / len(v), 4)

    def test_judge_page_costs_and_clips(self):
        page = (ROOT / "docs/judge/index.html").read_text()
        shown = dict(re.findall(r'^  (\w+): \["[^"]+", ([\d.]+),', page, re.M))
        self.assertEqual(set(shown), {"ltx25", "wan14b_lightning", "wan5b"})
        for m, usd in shown.items():
            self.assertEqual(float(usd), self.mean_cost("benchmarks/study-v3-2026-12-21/results.csv", m), m)
            for scene in ("s1_portrait", "s2_hands", "s3_walk", "s4_night"):
                for seed in (42, 1234, 2026):
                    self.assertTrue((ROOT / f"benchmarks/study-v3-2026-12-21/clips/v3_{m}_{scene}_s{seed}_00001_.mp4").exists())

    def test_ten_minute_table(self):
        self.assertEqual(self.mean_cost("benchmarks/update-2026-12-h3/results_ltx25.csv", "ltx25"), 0.0041)
        costs = (ROOT / "docs/costs.md").read_text()
        a, b = json.loads((ROOT / "benchmarks/update-2026-12-h3/ltx25_sessions.json").read_text())["sessions"]
        rows = [("120 clips", "120"), ("240 clips (2 tries)", "240"), ("360 clips (3 tries)", "360")]
        for label, n in rows:
            for s in (a, b):
                usd = (s["setup_min"] / 60 + int(n) * s["machine_sec_per_clip"] / 3600) * s["usd_per_hour"] + s["download_usd"]
                self.assertAlmostEqual(s["usd_for_clips"][n], usd, delta=0.006)
            lo, hi = b["usd_for_clips"][n], a["usd_for_clips"][n]
            self.assertIn(f"| {label} | US\\$ {hi:.2f} | US\\$ {lo:.2f} |", costs)
            self.assertIn(f"US\\$ {lo:.2f} – {hi:.2f}", (ROOT / "README.md").read_text())
            self.assertIn(f"US\\$ {lo:.2f} a {hi:.2f}".replace(".", ","), (ROOT / "README.pt-BR.md").read_text())
        for rate in (0.07, 0.08, 0.084, 0.126, 0.168):
            self.assertIn(" | ".join(f"US\\$ {rate * 600 * n:.0f}" for n in (1, 2, 3)), costs)

    def test_h3_results_cannot_be_committed(self):
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "benchmarks/update-2026-12-h3", "receipts"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        d = "benchmarks/update-2026-12-h3/"
        self.assertEqual({n for n in out if n.startswith(d) or "update-2026-12-h3" in n}, {d + n for n in (
            "base/minimax_h3_t2v.json", "prompts.json", "checkpoints_sha256.json", "host_preflight.json",
            "results_ltx25.csv", "ltx25_sessions.json")})
        self.assertNotIn("minimax", (ROOT / d / "results_ltx25.csv").read_text())

    def test_no_hunyuan_media_and_no_broken_links(self):
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        media = [n for n in out if re.search(r"\.(mp4|png|jpe?g|gif|webp)$", n) and (ROOT / n).exists()]
        self.assertGreater(len(media), 100)
        self.assertEqual([n for n in media if re.search("hunyuan|2x2|video_wall", n, re.I)], [])
        broken = []
        for n in out:
            if n.endswith(".md") and not n.startswith("docs/reference/") and (ROOT / n).exists():
                for link in re.findall(r'(?:\]\(|src="|href=")(?!https?:|#|mailto:)([^)"#\s]+)', (ROOT / n).read_text(encoding="utf-8")):
                    if not ((ROOT / n).parent / link).exists():
                        broken.append((n, link))
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
