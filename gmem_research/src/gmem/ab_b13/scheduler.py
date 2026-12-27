"""Single-writer scheduler: device selection, parallel dispatch, metering and resource recovery (§10.1)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid

from gmem.ab_b13 import meter, state
from gmem.ab_b13.util import EXIT_HOLD, EXIT_OK, EXIT_VIOLATION, EXIT_WAIT, FileLock, Hold, Wait, append_jsonl, now, read_json, read_jsonl, require, sha_file, write_json

RESOURCE_EXIT = 75
# The user's snapshot: physical 0 and 1 by PCI bus id.
PREFERRED_BUS = {0: "00000000:C7:00.0", 1: "00000000:CA:00.0"}
TASKS = {
    "b0": [{"stage": "B0", "arm": "B0", "model": "illada"}],
    "train": [{"stage": "B1", "arm": "FIX", "model": "illada"}, {"stage": "B1", "arm": "AR", "model": "ar"}],
    "infer-pair": [{"stage": "B2", "arm": "FIX-J", "model": "illada"}, {"stage": "B2", "arm": "AR", "model": "ar"}],
    "infer-serial": [{"stage": "B2", "arm": "FIX-S", "model": "illada"}],
}


class SystemDevices:
    """Read-only discovery through nvidia-smi plus a short torch probe for the visible set."""

    def smi(self) -> list[dict]:
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=index,uuid,pci.bus_id,name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"], text=True)
        rows = []
        for line in out.strip().splitlines():
            index, uid, bus, name, total, free, util = [x.strip() for x in line.split(",")]
            rows.append({"index": int(index), "uuid": uid, "bus": bus.upper(), "name": name, "total_mib": int(total), "free_mib": int(free), "util": util})
        return rows

    def visible_uuids(self) -> list[str]:
        code = "import torch,json;print(json.dumps(['GPU-'+str(torch.cuda.get_device_properties(i).uuid) for i in range(torch.cuda.device_count())]))"
        env = dict(os.environ)
        out = subprocess.check_output([sys.executable, "-c", code], text=True, env=env)
        return json.loads(out.strip().splitlines()[-1])

    def external(self, uid: str, running_own: bool) -> tuple[str, int | None]:
        try:
            apps = subprocess.check_output(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True)
            free = next((d["free_mib"] for d in self.smi() if d["uuid"] == uid), None)
        except Exception:
            return "UNKNOWN", None
        n = sum(1 for line in apps.splitlines() if line.startswith(uid))
        if n == 0:
            return "NOT_OBSERVED", free
        if not running_own or n >= 2:
            return "OBSERVED", free
        return "UNKNOWN", free  # a single process may be our own worker (PIDs are namespaced)


def select_devices(smi: list[dict], visible: list[str]) -> list[dict]:
    """Authorized devices only, in preference order (bus of physical 0 first)."""
    allowed = [d for d in smi if d["uuid"] in visible]
    return sorted(allowed, key=lambda d: (d["bus"] != PREFERRED_BUS[0], d["bus"] != PREFERRED_BUS[1], d["uuid"]))


def preferred_device(ctx, model: str, devices: list[dict], taken: set) -> dict | None:
    wanted = PREFERRED_BUS.get(ctx.cfg["scheduler"]["preferred_physical_index"][model])
    free = [d for d in devices if d["uuid"] not in taken]
    for d in free:
        if d["bus"] == wanted:
            return d
    return sorted(free, key=lambda d: d["uuid"])[0] if free else None


def arm_complete(ctx, batch: str, task: dict) -> bool:
    arm = task["arm"]
    if batch == "b0":
        return all((ctx.data / "train" / a / "summary.json").is_file() for a in ("BUG4", "FIX4"))
    if batch == "train":
        folder = ctx.data / "train" / arm
        if not (folder / "ADAPTER_OK.json").is_file():
            return False
        marker = read_json(folder / "ADAPTER_OK.json")
        require(sha_file(folder / "summary.json") == marker["summary_sha256"], "HOLD_DRIFT", f"{arm} summary changed")
        return True
    rows = read_jsonl(ctx.data / "pred" / "raw" / f"{arm}.jsonl")
    return len({r["request_id"] for r in rows}) == 57


def check_gate(ctx, batch: str) -> None:
    require((ctx.out / "ready.json").is_file() and read_json(ctx.out / "ready.json")["status"] == "READY_B0", "HOLD_GATE", "not READY_B0")
    if batch in ("train",):
        require((ctx.out / "b0.json").is_file() and read_json(ctx.out / "b0.json")["status"] == "TRAINABLE", "HOLD_GATE", "B0 not TRAINABLE")
    if batch in ("infer-pair", "infer-serial"):
        require(ctx.lock("endpoints").is_file(), "HOLD_GATE", "endpoints lock missing")
    if batch == "infer-serial":
        require((ctx.out / "structural.json").is_file(), "HOLD_GATE", "structural decision missing")


def has_effective_b0_updates(ctx) -> bool:
    return any((ctx.data / "train" / a / "metrics.jsonl").is_file() for a in ("BUG4", "FIX4"))


class Scheduler:
    def __init__(self, ctx, devices=None, launcher=None, sleep=time.sleep, clock_ns=time.monotonic_ns, completion=None, wait_resource=True):
        self.ctx = ctx
        self.devices = devices or SystemDevices()
        self.launcher = launcher or self._popen
        self.sleep = sleep
        self.clock_ns = clock_ns
        self.completion = completion or arm_complete
        self.wait_resource = wait_resource
        self.heartbeat_ns = int(ctx.cfg["telemetry"]["heartbeat_seconds"] * 1e9)

    # -- process handling ---------------------------------------------------------
    def _popen(self, ticket: dict, env: dict, stdout, stderr):
        command = [sys.executable, "-m", "gmem.ab_b13.worker", "--config", str(self.ctx.cfg_path), "--data-root", str(self.ctx.data), "--ticket", ticket["ticket_path"]]
        return subprocess.Popen(command, env=env, stdout=stdout, stderr=stderr, cwd=str(self.ctx.package))

    def _event(self, payload: dict) -> None:
        append_jsonl(self.ctx.out / "runtime" / "dispatch.jsonl", {"at": now(), **payload})

    def _attempt_number(self, batch: str, arm: str) -> int:
        events = read_jsonl(self.ctx.out / "runtime" / "dispatch.jsonl")
        return 1 + sum(1 for e in events if e.get("event") == "LAUNCH" and e.get("batch") == batch and e.get("arm") == arm)

    def launch(self, batch: str, task: dict, device: dict, ledger) -> dict:
        n = self._attempt_number(batch, task["arm"])
        attempt = f"{batch}-{task['arm']}-a{n:02d}"
        run_dir = self.ctx.out / "runtime" / task["stage"] / task["arm"] / attempt
        run_dir.mkdir(parents=True, exist_ok=False)
        prior = meter.summarize(read_jsonl(ledger.path))["by_arm"].get(task["arm"], {}).get("gpu_wall_seconds", 0.0)
        ticket = {
            "batch": batch, "stage": task["stage"], "arm": task["arm"], "model": task["model"], "attempt_id": attempt,
            "session_id": uuid.uuid4().hex, "device_uuid": device["uuid"], "run_dir": str(run_dir), "wall_before": prior,
            "run_id": read_json(self.ctx.out / "run.json")["run_id"],
            "lock_sha256": {p.stem: sha_file(p) for p in sorted((self.ctx.out / "locks").glob("*.json"))},
            "scheduler_pid": os.getpid(),
        }
        ticket["ticket_path"] = str(run_dir / "ticket.json")
        write_json(run_dir / "ticket.json", ticket)
        env = dict(os.environ)
        env.update({"CUDA_VISIBLE_DEVICES": device["uuid"], "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1",
                    "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONPATH": str(self.ctx.package / "src")})
        load, free = self.devices.external(device["uuid"], running_own=False)
        stdout = (run_dir / "stdout.log").open("wb")
        stderr = (run_dir / "stderr.log").open("wb")
        ledger.event("REQUEST", ticket, load, free)
        process = self.launcher(ticket, env, stdout, stderr)
        self._event({"event": "LAUNCH", "batch": batch, "arm": task["arm"], "attempt_id": attempt, "device_uuid": device["uuid"], "device_index": device["index"], "bus": device["bus"], "external_load": load, "free_mib": free, "worker_pid": getattr(process, "pid", None)})
        return {"task": task, "device": device, "ticket": ticket, "process": process, "files": (stdout, stderr), "last_beat": self.clock_ns()}

    def finish(self, job: dict, ledger, batch: str) -> dict:
        code = job["process"].returncode
        for handle in job["files"]:
            handle.close()
        load, free = self.devices.external(job["device"]["uuid"], running_own=False)
        ledger.event("RELEASE", job["ticket"], load, free)
        result_path = self.ctx.out / "runtime" / job["task"]["stage"] / job["task"]["arm"] / job["ticket"]["attempt_id"] / "result.json"
        result = read_json(result_path) if result_path.is_file() else {"status": "NO_RESULT"}
        self._event({"event": "EXIT", "batch": batch, "arm": job["task"]["arm"], "attempt_id": job["ticket"]["attempt_id"], "exit_code": code, "result_status": result.get("status"), "reason": result.get("reason"), "free_mib_after": free})
        return {"exit_code": code, "result": result, "free_after": free}

    # -- batch ---------------------------------------------------------------------
    def dispatch(self, batch: str) -> tuple[int, dict]:
        require(batch in TASKS, "HOLD_GATE", batch)
        ctx = self.ctx
        check_gate(ctx, batch)
        with FileLock(ctx.out / "runtime" / "dispatch.lock"):
            if batch == "infer-serial" and not read_json(ctx.out / "structural.json")["trigger_serial"]:
                self._event({"event": "SKIP_UPPER_BOUND", "batch": batch})
                state.update(ctx, done="infer_serial", stage="infer_serial", skip_serial="SKIP_UPPER_BOUND")
                return EXIT_OK, {"status": "SKIP_UPPER_BOUND", "gpu_requested": False}
            tasks = [t for t in TASKS[batch] if not self.completion(ctx, batch, t)]
            if not tasks:
                self._done(batch)
                return EXIT_OK, {"status": "ALREADY_COMPLETE", "gpu_requested": False}
            return self._run(batch, tasks)

    def _done(self, batch: str) -> None:
        name = {"b0": "b0_dispatch", "train": "train", "infer-pair": "infer_pair", "infer-serial": "infer_serial"}[batch]
        state.update(self.ctx, done=name, stage=name, execution="RUNNING", reasons=[])

    def _run(self, batch: str, tasks: list) -> tuple[int, dict]:
        ctx = self.ctx
        run_id = read_json(ctx.out / "run.json")["run_id"]
        ledger = meter.Ledger(ctx.out / "meter" / "ledger.jsonl", run_id, clock=self.clock_ns)
        probe = {"stage": "PROBE", "arm": "PROBE", "attempt_id": f"probe-{uuid.uuid4().hex[:8]}", "session_id": uuid.uuid4().hex, "device_uuid": "ALL_VISIBLE"}
        ledger.event("REQUEST", probe)
        visible = self.devices.visible_uuids()
        ledger.event("RELEASE", probe)
        devices = select_devices(self.devices.smi(), visible)
        write_json(ctx.out / "runtime" / f"devices_{batch}.json", {"at": now(), "inherited_CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"), "visible_uuids": visible, "devices": devices})
        if not devices:
            state.update(ctx, execution="WAIT_RESOURCE", reasons=["WAIT_RESOURCE:no authorized device"], next_command=f"dispatch --batch {batch}")
            raise Wait("WAIT_RESOURCE", "no authorized device visible")

        order_key = "train" if batch == "train" else "infer"
        order = ctx.cfg["scheduler"]["single_gpu_order"][order_key]
        key = {"train": lambda t: order.index(t["model"]), "infer-pair": lambda t: order.index(t["arm"])}.get(batch, lambda t: 0)
        queue = sorted(tasks, key=key)
        running: list = []
        tried: dict = {t["arm"]: [] for t in tasks}
        failures: list = []
        codes: list = []
        stop_all = False
        while queue or running:
            # Start everything that has a device before waiting on anything.
            for task in list(queue):
                if stop_all:
                    break
                taken = {j["device"]["uuid"] for j in running}
                if len(running) >= ctx.cfg["scheduler"]["max_workers"]:
                    break
                device = self._choose(batch, task, devices, taken, tried[task["arm"]])
                if device is None:
                    continue
                queue.remove(task)
                running.append(self.launch(batch, task, device, ledger))
                state.update(ctx, stage=batch, execution="RUNNING", worker_status={j["task"]["arm"]: {"device_uuid": j["device"]["uuid"], "attempt_id": j["ticket"]["attempt_id"]} for j in running})
            if not running:
                if stop_all or not queue:
                    break
                codes.append(self._wait_for_resource(batch, queue, devices, tried, ledger))
                if codes[-1] != EXIT_OK:
                    return codes[-1], {"status": "WAIT_RESOURCE", "pending": [t["arm"] for t in queue], "failures": failures}
                codes.pop()
                continue
            self.sleep(1.0)
            beat = self.clock_ns()
            for job in running:
                if beat - job["last_beat"] >= self.heartbeat_ns:
                    load, free = self.devices.external(job["device"]["uuid"], running_own=True)
                    ledger.event("HEARTBEAT", job["ticket"], load, free)
                    job["last_beat"] = beat
            for job in list(running):
                if job["process"].poll() is None:
                    continue
                running.remove(job)
                outcome = self.finish(job, ledger, batch)
                meter.write_summary(ctx)
                task, device = job["task"], job["device"]
                code = outcome["exit_code"]
                if code == 0 and self.completion(ctx, batch, task):
                    self._event({"event": "TASK_COMPLETE", "batch": batch, "arm": task["arm"], "attempt_id": job["ticket"]["attempt_id"]})
                    continue
                if code == RESOURCE_EXIT:
                    failures.append({"arm": task["arm"], "device_uuid": device["uuid"], "attempt_id": job["ticket"]["attempt_id"], "reason": outcome["result"].get("reason"), "free_after": outcome["free_after"]})
                    tried[task["arm"]].append({"uuid": device["uuid"], "free_after": outcome["free_after"]})
                    queue.append(task)
                    continue
                codes.append(EXIT_VIOLATION if code == 40 else EXIT_HOLD)
                failures.append({"arm": task["arm"], "exit_code": code, "reason": outcome["result"].get("reason")})
                if code == 40:
                    stop_all = True
                    for other in running:
                        other["process"].terminate()
            meter.write_summary(ctx)
        state.update(ctx, worker_status={})
        if codes:
            state.update(ctx, execution="HOLD", reasons=[f"HOLD:{f['arm']}:{f.get('reason')}" for f in failures])
            return max(codes), {"status": "HOLD", "failures": failures}
        require(all(self.completion(ctx, batch, t) for t in TASKS[batch]), "HOLD_INCOMPLETE", "targets missing after dispatch")
        self._done(batch)
        return EXIT_OK, {"status": "COMPLETE", "recoveries": failures, "devices": [{k: d[k] for k in ("index", "uuid", "bus")} for d in devices]}

    def _choose(self, batch, task, devices, taken, tried) -> dict | None:
        """Retry once on the same card, then another authorized card of the same model."""
        if tried:
            first = tried[0]["uuid"]
            same_count = sum(1 for x in tried if x["uuid"] == first)
            if same_count < 2:
                return next((d for d in devices if d["uuid"] == first and d["uuid"] not in taken), None)
            if batch == "b0" and has_effective_b0_updates(self.ctx):
                return None
            names = {d["name"] for d in devices if d["uuid"] == first}
            used = {x["uuid"] for x in tried}
            return next((d for d in devices if d["uuid"] not in used and d["uuid"] not in taken and d["name"] in names), None)
        if batch == "infer-serial":
            previous = [e for e in read_jsonl(self.ctx.out / "runtime" / "dispatch.jsonl") if e.get("event") == "LAUNCH" and e.get("arm") == "FIX-J"]
            if previous:
                match = next((d for d in devices if d["uuid"] == previous[-1]["device_uuid"] and d["uuid"] not in taken), None)
                if match:
                    return match
        return preferred_device(self.ctx, task["model"], devices, taken)

    def _wait_for_resource(self, batch, queue, devices, tried, ledger) -> int:
        """All candidates failed: poll read-only until free memory grows past the failure observation."""
        for task in queue:
            history = tried[task["arm"]]
            total = {d["uuid"]: d["total_mib"] for d in devices}
            if history and all((h["free_after"] or 0) >= 0.98 * total.get(h["uuid"], 1) for h in history):
                state.update(self.ctx, execution="HOLD_RESOURCE", reasons=[f"HOLD_RESOURCE:{task['arm']} fails on an otherwise empty device"])
                raise Hold("HOLD_RESOURCE", f"{task['arm']} cannot run at full device capacity")
        state.update(self.ctx, execution="WAIT_RESOURCE", reasons=[f"WAIT_RESOURCE:{t['arm']}" for t in queue], next_command=f"dispatch --batch {batch}")
        self._event({"event": "WAIT_RESOURCE", "batch": batch, "arms": [t["arm"] for t in queue]})
        if not self.wait_resource:
            return EXIT_WAIT
        while True:
            self.sleep(self.ctx.cfg["scheduler"]["resource_poll_seconds"])
            try:
                current = {d["uuid"]: d for d in self.devices.smi()}
            except Exception:
                return EXIT_WAIT
            for task in queue:
                for h in tried[task["arm"]]:
                    d = current.get(h["uuid"])
                    if d and (h["free_after"] is None or d["free_mib"] > h["free_after"]):
                        tried[task["arm"]].clear()
                        return EXIT_OK
