"""AT09aa: run a real Atlas RUA worker through a bounded JSONL IPC gate."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import agent_protocol as wire
import aspire_compat as compat


PROTOCOL = "atlas-rua-external-worker-ipc-v1"
STAGES = (0, 1, 2, 3)
MAX_LINE = 530001


def need(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def receive(stream):
    line = stream.readline(MAX_LINE)
    need(line and line.endswith(b"\n") and len(line) <= MAX_LINE, "worker stdout framing")
    try:
        value = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ValueError("worker stdout was not JSON") from exc
    need(encode(value) + b"\n" == line, "worker JSON canonicalization drift")
    return value


def check_info(info):
    need(type(info) is dict and set(info) == {
        "policy", "prompts", "torch", "transformers", "dtype", "device", "decoder", "warmups"},
         "unexpected worker handshake")
    need(info["policy"] == wire.PIN, "worker policy pin mismatch")
    need(info["prompts"] == wire.instructions_pin(), "worker prompt pin mismatch")
    need(type(info["torch"]) is str and type(info["transformers"]) is str
         and type(info["device"]) is str and info["device"], "worker profile fields")
    need(info["dtype"] == "bfloat16" and info["decoder"] == "greedy_sdpa"
         and info["warmups"] == 2, "worker decode profile mismatch")


def row(index, stage, packet, reply, elapsed_ns):
    wire.check(stage, reply)
    query = digest(packet)
    need(reply["query"] == query, "reply to a different input")
    need(type(elapsed_ns) is int and elapsed_ns >= int(reply["ms"] * 1e6),
         "host round trip shorter than worker self-time")
    return {
        "call_id": f"ipc:{index}",
        "stage": stage,
        "query": query,
        "choice": reply["choice"],
        "response": reply["response"],
        "tokens": reply["tokens"],
        "worker_ms": reply["ms"],
        "host_ms": elapsed_ns / 1e6,
    }


def worker_environment(base=None):
    """Keep loader paths needed by the selected isolated runtime."""
    source = os.environ if base is None else base
    env = {key: source[key] for key in
           ("PATH", "HOME", "LANG", "PYTHONPATH", "LD_LIBRARY_PATH")
           if key in source}
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               TOKENIZERS_PARALLELISM="false")
    return env


def runtime_executable(path):
    """Validate a runtime path without resolving a venv symlink to system Python."""
    path = Path(path).absolute()
    need(path.is_file(), "worker runtime missing")
    return path


def run(args):
    worker = args.worker.resolve(strict=True)
    checkpoint = args.checkpoint.resolve(strict=True)
    python = runtime_executable(args.python)
    need(worker.name == "agent_worker.py", "unexpected worker entrypoint")
    need(checkpoint.is_dir() and python.is_file(), "worker assets missing")
    need(type(args.gpu) is int and args.gpu >= 0, "invalid GPU")
    env = worker_environment()
    argv = [str(python), str(worker), "--serve", "--gpu", str(args.gpu),
            "--checkpoint", str(checkpoint)]
    start = time.perf_counter_ns()
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=worker.parent, env=env) as proc:
        info = receive(proc.stdout)
        check_info(info)
        rows = []
        packets = {}
        for stage in STAGES:
            packet = wire.synthetic(stage)
            packets[stage] = packet
            proc.stdin.write(packet + b"\n")
            proc.stdin.flush()
            mark = time.perf_counter_ns()
            reply = receive(proc.stdout)
            rows.append(row(len(rows), stage, packet, reply, time.perf_counter_ns() - mark))
        # A repeated identical packet is a determinism check, not a cache hit.
        packet = packets[0]
        proc.stdin.write(packet + b"\n")
        proc.stdin.flush()
        mark = time.perf_counter_ns()
        repeat = receive(proc.stdout)
        rows.append(row(len(rows), 0, packet, repeat, time.perf_counter_ns() - mark))
        need(rows[0]["choice"] == rows[-1]["choice"]
             and rows[0]["response"] == rows[-1]["response"]
             and rows[0]["tokens"] == rows[-1]["tokens"], "non-deterministic repeated input")
        usage_rows = [{
            "call_id": item["call_id"], "source": "policy",
            "prompt_sha256": item["query"], "response_sha256": item["response"],
            "tokens": item["tokens"], "latency_ms": item["worker_ms"],
        } for item in rows]
        usage = {"by_source": {"policy": usage_rows}}
        compat.validate_usage(usage)
        proc.stdin.write(b"QUIT\n")
        proc.stdin.flush()
        need(proc.wait(timeout=90) == 0, "worker did not exit cleanly")
        stderr = proc.stderr.read()
    receipt = {
        "protocol": PROTOCOL,
        "worker": str(worker.name),
        "model_revision": args.model_revision,
        "gpu": args.gpu,
        "worker_info": info,
        "rows": rows,
        "model_usage": usage,
        "stderr": {"bytes": len(stderr), "sha256": digest(stderr)},
        "elapsed_ms": (time.perf_counter_ns() - start) / 1e6,
        "physical_trials": 0,
        "model_scores": 0,
        "official_compatibility": False,
    }
    verify(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(encode(receipt) + b"\n")
    print(json.dumps({"protocol": PROTOCOL, "status": "passed", "calls": len(rows),
                      "physical_trials": 0, "model_scores": 0}, indent=2))


def verify(receipt):
    need(type(receipt) is dict and receipt.get("protocol") == PROTOCOL, "wrong receipt protocol")
    need(receipt.get("official_compatibility") is False and receipt.get("physical_trials") == 0
         and receipt.get("model_scores") == 0, "score boundary drift")
    check_info(receipt.get("worker_info"))
    rows = receipt.get("rows")
    need(type(rows) is list and len(rows) == 5, "wrong IPC call count")
    queries = set()
    for index, item in enumerate(rows):
        need(type(item) is dict and set(item) == {
            "call_id", "stage", "query", "choice", "response", "tokens", "worker_ms", "host_ms"},
             "invalid IPC row")
        need(item["call_id"] == f"ipc:{index}" and item["stage"] in STAGES, "IPC row order")
        if index == len(rows) - 1:
            need(item["query"] == rows[0]["query"], "repeat query is not the first query")
        else:
            need(item["query"] not in queries, "unexpected duplicate query row")
        queries.add(item["query"])
        wire.check(item["stage"], {"query": item["query"], "response": item["response"],
                                   "choice": item["choice"], "tokens": item["tokens"],
                                   "ms": item["worker_ms"]})
        need(type(item["host_ms"]) is float and item["host_ms"] > 0
             and item["host_ms"] >= item["worker_ms"], "invalid host timing")
    need(rows[0]["stage"] == rows[-1]["stage"] == 0
         and rows[0]["choice"] == rows[-1]["choice"]
         and rows[0]["response"] == rows[-1]["response"]
         and rows[0]["tokens"] == rows[-1]["tokens"], "repeatability failure")
    compat.validate_usage(receipt.get("model_usage"))
    stderr = receipt.get("stderr")
    need(type(stderr) is dict and set(stderr) == {"bytes", "sha256"}
         and type(stderr["bytes"]) is int and stderr["bytes"] >= 0
         and len(stderr["sha256"]) == 64, "stderr receipt")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--gpu", type=int)
    parser.add_argument("--model-revision", default="unknown")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b"\r\n", b"\n")
        receipt = json.loads(raw)
        verify(receipt)
        need(encode(receipt) + b"\n" == raw, "receipt bytes changed")
        print(digest(raw))
        return
    for value, name in ((args.python, "--python"), (args.worker, "--worker"),
                        (args.checkpoint, "--checkpoint"), (args.out, "--out")):
        if value is None:
            parser.error(f"--run requires {name}")
    run(args)


if __name__ == "__main__":
    main()
