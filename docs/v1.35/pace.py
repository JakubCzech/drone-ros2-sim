"""Compare drain-first and latest-first service order at 8 ms."""
import argparse
from collections import defaultdict
import csv
import json
from multiprocessing import get_context
from pathlib import Path
import os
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
BUDGETS_MS = (8,)
LAYOUTS = ('drain_first', 'latest_first')
READERS = {'drain_first': ('drain', 'single', 'latest'),
           'latest_first': ('latest', 'single', 'drain')}


def until(target):
    remaining = target-perf_counter_ns()
    if remaining > 0:
        sleep(remaining/1e9)


def trial_order(number):
    pairs = [(layout, budget) for layout in LAYOUTS for budget in BUDGETS_MS]
    shift = number % len(pairs)
    return pairs[shift:]+pairs[:shift]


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


def sender(pipe, topic, expected):
    rclpy.init(args=[])
    node = Node(f'sim_layout_source_{expected}')
    try:
        pub = node.create_publisher(DiagnosticArray, topic, 16)
        deadline = monotonic()+15
        while pub.get_subscription_count() != expected:
            if monotonic() > deadline:
                raise TimeoutError(f'Expected {expected} local subscriptions')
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
    def __init__(self, topic, policy, layout):
        self.policy = policy
        depth, self.budget = POLICIES[policy]
        self.retry = self.budget > 1
        self.node = Node(f'sim_layout_{layout}_{policy}')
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
        self.lates = []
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
                self.lates.append((now, key, received-start, notice))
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


class Session:
    def __init__(self, layout):
        self.layout = layout
        self.topic = f'/layout_{uuid4().hex}/state'
        ctx = get_context('spawn')
        self.parent, child = ctx.Pipe()
        self.process = ctx.Process(target=sender, args=(child, self.topic, len(READERS[layout])))
        self.process.start()
        child.close()
        self.readers = [Reader(self.topic, policy, layout) for policy in READERS[layout]]
        if receive(self.parent) != 'ready':
            raise RuntimeError('ROS discovery failed')

    def close(self):
        if self.process.is_alive():
            try:
                self.parent.send(None)
            except BrokenPipeError:
                pass
        self.parent.close()
        self.process.join(5)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()
        for reader in self.readers:
            reader.close()
        if self.process.exitcode:
            raise RuntimeError('Publisher exited unexpectedly')


def run(path, out, seed=None, case=None):
    streams = read_streams(path)
    selected = [(key, frames) for key, frames in streams.items()
                if (seed is None or key[0] == seed) and (case is None or key[1] == case)]
    if not selected:
        raise ValueError('No matching streams')
    rclpy.init(args=[])
    sessions = {}
    rows, publications, receipts, ticks, hosts, lates = [], [], [], [], [], []
    try:
        done = 0
        for number, ((seed_i, case_i, fault, decision), frames) in enumerate(streams.items()):
            if (seed_i, case_i, fault, decision) not in {key for key, _ in selected}:
                continue
            start_pause, end_pause = pause(fault, decision)
            for rank, (layout, budget_ms) in enumerate(trial_order(number)):
                session = sessions.get(layout)
                if session is None:
                    sessions[layout] = session = Session(layout)
                readers = session.readers
                trial = [(f'{number}/{layout}/{budget_ms}/{i}', t, n)
                         for i, (t, n) in enumerate(frames)]
                expected = {key: n for key, _, n in trial}
                for reader in readers:
                    reader.prepare()
                load_start = os.getloadavg()[0]
                session.parent.send(trial)
                start = receive(session.parent)
                order = readers
                margin = budget_ms*1_000_000
                for now in range(FIRST+1, decision+1):
                    if start_pause <= now < end_pause:
                        continue
                    until(start+(now-FIRST)*TICK-margin)
                    for reader in order:
                        reader.spin(now, start, expected)
                published = receive(session.parent)
                load_end = os.getloadavg()[0]
                common = dict(seed=seed_i, case=case_i, fault=fault,
                              layout=layout, budget_ms=budget_ms)
                delays = []
                for (key, step, _), actual in zip(trial, published, strict=True):
                    publications.append(dict(**common, key=key, sent_tick=step, elapsed_ns=actual))
                    delays.append(actual-(step-FIRST)*TICK)
                delays.sort()
                drain = next(reader for reader in readers if reader.policy == 'drain')
                hosts.append(dict(**common, load_start=f'{load_start:.3f}',
                                  load_end=f'{load_end:.3f}',
                                  pub_p95_ns=delays[max(0, (95*len(delays)+99)//100-1)],
                                  pub_max_ns=delays[-1], drain_skipped=drain.skipped))
                for reader in readers:
                    for t, key, elapsed, _ in reader.samples:
                        receipts.append(dict(**common, reader=reader.policy, key=key,
                                             service_tick=t, elapsed_ns=elapsed))
                    for t, key, elapsed, notice in reader.lates:
                        lates.append(dict(**common, reader=reader.policy, key=key,
                                          service_tick=t, elapsed_ns=elapsed,
                                          source_tick=notice.source, mode=notice.mode))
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
                        rows.append(dict(**common, trial_rank=rank, policy=policy,
                                         skipped=reader.skipped, late=reader.late,
                                         foreign=reader.foreign, first_tick=first_tick,
                                         **state.snapshot(1125, decision)))
                done += 1
                if done % 20 == 0:
                    print(done, 'replays', flush=True)
        out.mkdir(parents=True, exist_ok=True)
        for name, values in [('dds', rows), ('published', publications),
                             ('received', receipts), ('ticks', ticks), ('host', hosts)]:
            write_csv(out/(name+'.csv'), values)
        if lates:
            write_csv(out/'late.csv', lates)
        else:
            (out/'late.csv').write_text(
                'seed,case,fault,layout,budget_ms,reader,key,service_tick,elapsed_ns,source_tick,mode\n')
        summary = dict(rmw=get_rmw_implementation_identifier(), streams=len(selected),
                       replays=done, retry_empty_spin=True, budgets_ms=list(BUDGETS_MS),
                       layouts=list(LAYOUTS), published=len(publications),
                       received=len(receipts), ticks=len(ticks), hosts=len(hosts),
                       late=len(lates))
        (out/'dds.json').write_text(json.dumps(summary, indent=2)+'\n')
        print(summary)
    finally:
        for session in sessions.values():
            session.close()
        rclpy.try_shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--streams', type=Path,
                        default=Path(__file__).resolve().parents[1]/'v1.18'/'streams.csv')
    parser.add_argument('--out', type=Path, default=Path('reports/order-pair'))
    parser.add_argument('--seed', type=int)
    parser.add_argument('--case')
    args = parser.parse_args()
    run(args.streams, args.out, args.seed, args.case)
