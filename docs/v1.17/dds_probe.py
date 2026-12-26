"""Two-process ROS 2 loopback test of the simulated feedback channel.

Run in an isolated ROS domain. Simulated faults occur before publish. Each
exchange waits for the camera callback, without advancing the simulation.
"""
import argparse
from collections import deque
import json
from math import ceil
from multiprocessing import get_context
from pathlib import Path
from time import monotonic, perf_counter_ns
from uuid import uuid4

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.utilities import get_rmw_implementation_identifier
from std_msgs.msg import String

from drone_lab import mode_eval as study
from drone_lab.mode_channel import Sample, STRATEGIES

TRIALS = ((1934, 'edge10', 'd10'), (1934, 'edge20', 'd30'),
          (1945, 'edge90', 'miss'), (1945, 'last_two_lost', 'blackout'),
          (1956, 'first_lost_slow_second', 'replay'),
          (1956, 'last_two_lost', 'd100'), (1956, 'edge90', 'd50'))
TICK_NS = 10_000_000


def message(sample):
    msg = DiagnosticArray()
    sec, ns = divmod(sample.source*TICK_NS, 1_000_000_000)
    msg.header.stamp.sec, msg.header.stamp.nanosec = sec, ns
    msg.status = [DiagnosticStatus(name='simulated_flight', message=sample.mode)]
    return msg


def parse(msg):
    stamp = msg.header.stamp
    if (stamp.nanosec % TICK_NS or stamp.nanosec >= 1_000_000_000 or
            len(msg.status) != 1 or msg.status[0].name != 'simulated_flight'):
        raise ValueError('Unexpected simulated mode message')
    return Sample(stamp.sec*100+stamp.nanosec//TICK_NS, msg.status[0].message)


def wait_for(executor, ready, seconds=10):
    deadline = monotonic()+seconds
    while not ready():
        if monotonic() >= deadline:
            raise TimeoutError('ROS discovery or mode delivery timed out')
        executor.spin_once(timeout_sec=.02)


def publisher(pipe, root):
    # Dispatch uses a local pipe. The only path for a mode to reach the
    # receiving algorithm is the ROS subscription in the other process.
    rclpy.init(args=[])
    node = Node('simulated_mode_source')
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    try:
        plain = node.create_publisher(String, root+'/mode', 1)
        stamped = node.create_publisher(DiagnosticArray, root+'/state', 1)
        wait_for(executor, lambda: all(p.get_subscription_count() == 1 for p in (plain, stamped)))
        pipe.send('ready')
        while (item := pipe.recv()) is not None:
            sample, timed = item
            pub = stamped if timed else plain
            msg = message(sample) if timed else String(data=sample.mode)
            start = perf_counter_ns()
            pub.publish(msg)
            pipe.send(start)
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.try_shutdown()
        pipe.close()


def stats(values):
    samples = sorted(values)
    return dict(count=len(samples), p50_us=samples[ceil(len(samples)*.5)-1],
                p95_us=samples[ceil(len(samples)*.95)-1], max_us=samples[-1])


def run(out):
    context = get_context('spawn')
    pipe, peer = context.Pipe()
    root = '/sim_probe_'+uuid4().hex
    process = context.Process(target=publisher, args=(peer, root))
    process.start()
    peer.close()
    rclpy.init(args=[])
    receiver = Node('simulated_mode_camera')
    executor = SingleThreadedExecutor()
    executor.add_node(receiver)
    received = deque()
    durations = {'plain': [], 'stamped': []}
    rows = []

    def callback(msg):
        received.append((perf_counter_ns(), msg))

    def response():
        if not pipe.poll(15):
            raise TimeoutError('Mode source did not respond')
        return pipe.recv()

    def exchange(sample, timed):
        pipe.send((sample, timed))
        wait_for(executor, lambda: bool(received), 3)
        stop, msg = received.popleft()
        start = response()
        if stop < start or timed != isinstance(msg, DiagnosticArray):
            raise ValueError('Unexpected clock or topic')
        durations['stamped' if timed else 'plain'].append((stop-start)/1000)
        # Only the scorer records the untimed source. Plain decisions use
        # the received string in arrival order and never consult this age.
        result = parse(msg) if timed else Sample(sample.source, msg.data)
        if result != sample:
            raise ValueError('Mode payload changed in transit')
        return result

    try:
        receiver.create_subscription(String, root+'/mode', callback, 1)
        receiver.create_subscription(DiagnosticArray, root+'/state', callback, 1)
        if response() != 'ready':
            raise RuntimeError('ROS discovery failed')
        study.research.init_worker()
        for key in TRIALS:
            for policy in STRATEGIES:
                job = (*key, policy)
                row = study.measure(job, *study.flight(job, exchange))
                rows.append(row)
                print(*job, row['outside_ms'], row['shifted'], flush=True)
        if sum(len(v) for v in durations.values()) != sum(r['delivered'] for r in rows):
            raise ValueError('Incomplete callback accounting')
        result = dict(rmw=get_rmw_implementation_identifier(), flights=len(rows),
                      callback_us={k: stats(v) for k, v in durations.items()})
        out.mkdir(parents=True, exist_ok=True)
        study.write_csv(out/'dds_flights.csv', rows)
        study.research.save(out/'dds.json', result)
        print(json.dumps(result))
    finally:
        if process.is_alive():
            try:
                pipe.send(None)
            except BrokenPipeError:
                pass
        pipe.close()
        process.join(5)
        if process.is_alive():
            process.terminate()
            process.join()
        executor.shutdown()
        receiver.destroy_node()
        rclpy.try_shutdown()
    if process.exitcode:
        raise RuntimeError('Mode publisher ended unexpectedly')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/mode'))
    run(parser.parse_args().out)
