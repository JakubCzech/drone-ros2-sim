"""Paced ROS 2 replay comparing 3, 5 and 8 ms queue service in a 10 ms tick."""
import argparse
from collections import defaultdict
import csv
import json
from multiprocessing import get_context
from pathlib import Path
from time import monotonic, perf_counter_ns, sleep
from uuid import uuid4

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.utilities import get_rmw_implementation_identifier

from drone_lab.experiment import write_csv
from drone_lab.mode_backlog import Notice, POLICIES, Receiver, pause

TICK = 10_000_000
FIRST = 1120
BUDGETS_MS = (3, 5, 8)
READERS = ('latest', 'single', 'drain')


def until(target):
    remaining = target-perf_counter_ns()
    if remaining > 0:
        sleep(remaining/1e9)


def budget_order(number, budgets=BUDGETS_MS):
    shift = number % len(budgets)
    return budgets[shift:]+budgets[:shift]


def message(key, notice):
    msg = DiagnosticArray()
    msg.header.stamp.sec, msg.header.stamp.nanosec = divmod(notice.source*TICK, 10**9)
    tag = '' if notice.hold_start is None else str(notice.hold_start)
    msg.status = [DiagnosticStatus(name='sim_mode', hardware_id=key, message=notice.mode,
                                   values=[KeyValue(key='hold_start_tick', value=tag)])]
    return msg


def parse(msg):
    stamp = msg.header.stamp
    if len(msg.status) != 1 or stamp.nanosec % TICK:
        raise ValueError('Unexpected mode stamp')
    status = msg.status[0]
    if (status.name != 'sim_mode' or len(status.values) != 1 or
            status.values[0].key != 'hold_start_tick'):
        raise ValueError('Unexpected mode metadata')
    value = status.values[0].value
    return status.hardware_id, Notice(100*stamp.sec+stamp.nanosec//TICK,
                                      status.message, int(value) if value else None)


def sender(pipe, topic):
    rclpy.init(args=[])
    node = Node('sim_budget_source')
    try:
        pub = node.create_publisher(DiagnosticArray, topic, 16)
        deadline = monotonic()+15
        while pub.get_subscription_count() != 3:
            if monotonic() > deadline:
                raise TimeoutError('Expected three local subscriptions')
            rclpy.spin_once(node, timeout_sec=.02)
        pipe.send('ready')
        while (trial := pipe.recv()) is not None:
            prepared = [(step, message(key, n)) for key, step, n in trial]
            start = perf_counter_ns()+50_000_000
            pipe.send(start)
            times = []
            for step, msg in prepared:
                until(start+(step-FIRST)*TICK)
                times.append(perf_counter_ns()-start)
                pub.publish(msg)
            pipe.send(times)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
        pipe.close()


class Reader:
    def __init__(self, topic, policy):
        self.policy = policy
        depth, self.budget = POLICIES[policy]
        self.retry = self.budget > 1
        self.node = Node('sim_budget_'+policy)
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.node.create_subscription(DiagnosticArray, topic, self.receive, depth)
        self.packets = []

    def receive(self, msg):
        received = perf_counter_ns()
        key, notice = parse(msg)
        self.packets.append((received, key, notice))

    def prepare(self):
        for _ in range(10):
            self.executor.spin_once(timeout_sec=0.)
        self.packets.clear()
        self.samples = []
        self.ticks = []
        self.skipped = self.late = self.foreign = 0

    def spin(self, now, start, expected):
        deadline = start+(now-FIRST)*TICK
        began = perf_counter_ns()
        if began >= deadline:
            self.skipped += 1
            self.ticks.append((now, began-start, perf_counter_ns()-start, 0, 1))
            return
        empty = taken = 0
        while taken < self.budget:
            if perf_counter_ns() >= deadline:
                break
            self.executor.spin_once(timeout_sec=0.)
            if not self.packets:
                if self.retry and not empty:
                    empty = 1
                    continue
                break
            empty = 0
            taken += 1
            received, key, notice = self.packets.pop()
            if key not in expected:
                self.foreign += 1
                continue
            if notice != expected[key]:
                raise ValueError('ROS payload differs from input')
            if received >= deadline:
                self.late += 1
                continue
            self.samples.append((now, key, received-start, notice))
        self.ticks.append((now, began-start, perf_counter_ns()-start, taken, 0))

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()


def receive(pipe):
    if not pipe.poll(20):
        raise TimeoutError('No response from the publisher')
    return pipe.recv()


def read_streams(path):
    streams = defaultdict(list)
    with path.open(encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            key = int(row['seed']), row['case'], row['fault'], int(row['decision_tick'])
            notice = Notice(int(row['source_tick']), row['mode'],
                            int(row['hold_start']) if row['hold_start'] else None)
            streams[key].append((int(row['sent_tick']), notice))
    if not streams:
        raise ValueError('Empty stream file')
    return streams


def run(path, out, seed=None, case=None, budgets=BUDGETS_MS):
    streams = read_streams(path)
    selected = [(key, frames) for key, frames in streams.items()
                if (seed is None or key[0] == seed) and (case is None or key[1] == case)]
    if not selected:
        raise ValueError('No matching streams')
    topic = '/budget_'+uuid4().hex+'/state'
    ctx = get_context('spawn')
    parent, child = ctx.Pipe()
    process = ctx.Process(target=sender, args=(child, topic))
    process.start()
    child.close()
    rclpy.init(args=[])
    readers = [Reader(topic, policy) for policy in READERS]
    rows, publications, receipts, ticks = [], [], [], []
    try:
        if receive(parent) != 'ready':
            raise RuntimeError('ROS discovery failed')
        done = 0
        for number, ((seed_i, case_i, fault, decision), frames) in enumerate(streams.items()):
            if (seed_i, case_i, fault, decision) not in {key for key, _ in selected}:
                continue
            start_pause, end_pause = pause(fault, decision)
            order_b = budget_order(number, budgets)
            for rank, budget_ms in enumerate(order_b):
                trial = [(f'{number}/{budget_ms}/{i}', t, n) for i, (t, n) in enumerate(frames)]
                expected = {key: n for key, _, n in trial}
                for reader in readers:
                    reader.prepare()
                parent.send(trial)
                start = receive(parent)
                i = (number+rank) % len(readers)
                order = readers[i:]+readers[:i]
                margin = budget_ms*1_000_000
                for now in range(FIRST+1, decision+1):
                    if start_pause <= now < end_pause:
                        continue
                    until(start+(now-FIRST)*TICK-margin)
                    for reader in order:
                        reader.spin(now, start, expected)
                published = receive(parent)
                common = dict(seed=seed_i, case=case_i, fault=fault, budget_ms=budget_ms)
                for (key, step, _), actual in zip(trial, published, strict=True):
                    publications.append(dict(**common, key=key, sent_tick=step, elapsed_ns=actual))
                for reader in readers:
                    for t, key, elapsed, _ in reader.samples:
                        receipts.append(dict(**common, reader=reader.policy, key=key,
                                             service_tick=t, elapsed_ns=elapsed))
                    for tick, began, finished, taken, missed in reader.ticks:
                        ticks.append(dict(**common, reader=reader.policy, service_tick=tick,
                                          started_ns=began, finished_ns=finished,
                                          taken=taken, missed=missed))
                    variants = ('drain', 'history') if reader.policy == 'drain' else (reader.policy,)
                    for policy in variants:
                        state = Receiver(policy)
                        for t, _, _, n in reader.samples:
                            state.accept(n, t)
                        first_tick = next((tick for tick, *_, missed in reader.ticks
                                           if not missed and tick >= end_pause), '')
                        rows.append(dict(**common, budget_rank=rank, policy=policy,
                                         skipped=reader.skipped, late=reader.late,
                                         foreign=reader.foreign, first_tick=first_tick,
                                         **state.snapshot(1125, decision)))
                done += 1
                if done % 15 == 0:
                    print(done, 'replays', flush=True)
        out.mkdir(parents=True, exist_ok=True)
        for name, values in [('dds', rows), ('published', publications),
                             ('received', receipts), ('ticks', ticks)]:
            write_csv(out/(name+'.csv'), values)
        summary = dict(rmw=get_rmw_implementation_identifier(), streams=len(selected),
                       replays=done, retry_empty_spin=True, budgets_ms=list(budgets),
                       published=len(publications), received=len(receipts), ticks=len(ticks))
        (out/'dds.json').write_text(json.dumps(summary, indent=2)+'\n')
        print(summary)
    finally:
        if process.is_alive():
            try:
                parent.send(None)
            except BrokenPipeError:
                pass
        parent.close()
        process.join(5)
        if process.is_alive():
            process.terminate()
            process.join()
        for reader in readers:
            reader.close()
        rclpy.try_shutdown()
    if process.exitcode:
        raise RuntimeError('Publisher exited unexpectedly')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--streams', type=Path,
                        default=Path(__file__).resolve().parents[1]/'v1.18'/'streams.csv')
    parser.add_argument('--out', type=Path, default=Path('reports/budget'))
    parser.add_argument('--seed', type=int)
    parser.add_argument('--case')
    parser.add_argument('--budget', type=int, choices=BUDGETS_MS, action='append')
    args = parser.parse_args()
    run(args.streams, args.out, args.seed, args.case,
        tuple(args.budget) if args.budget else BUDGETS_MS)
