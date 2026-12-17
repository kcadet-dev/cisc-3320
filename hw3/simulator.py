import argparse
import csv

class SimProcess:
    def __init__(self, pid, arrival_time, burst_time, priority=0):
        self.pid = pid
        self.arrival_time = arrival_time
        self.burst_time = burst_time
        self.remaining_time = burst_time
        self.priority = priority
        self.start_time = None
        self.completion_time = None
        self.queue_events = []

def read_workload(filename):
    processes = []
    with open(filename, newline='') as file:
        for row in csv.reader(file):
            if not row:
                continue
            pid, arrival, burst, priority = row
            arrival, burst, priority = int(arrival), int(burst), int(priority)
            if arrival < 0 or burst <= 0:
                raise ValueError('Arrival must be nonnegative and burst must be positive')
            for process in processes:
                if process.pid == pid:
                    raise ValueError('Duplicate PID: ' + pid)
            processes.append(SimProcess(pid, arrival, burst, priority))
    if not processes:
        raise ValueError('Workload is empty')
    return processes

def arrival_order(process):
    return process.arrival_time


def run_process(process, time, duration, timeline):
    if process.start_time is None:
        process.start_time = time
    timeline.append((process.pid, time, time + duration))
    process.remaining_time -= duration
    if process.remaining_time == 0:
        process.completion_time = time + duration
    return time + duration


def nonpreemptive_schedule(processes, policy):
    pending = sorted(processes, key=arrival_order)
    time = 0
    timeline = []

    while pending:
        ready = []
        for process in pending:
            if process.arrival_time <= time:
                ready.append(process)
        if not ready:
            time = pending[0].arrival_time
            continue

        process = ready[0]
        for other in ready:
            if policy == 'sjf' and other.burst_time < process.burst_time:
                process = other
            elif policy == 'priority':
                if effective_priority(other, time) < effective_priority(process, time):
                    process = other

        time = run_process(process, time, process.remaining_time, timeline)
        pending.remove(process)
    return timeline


def fcfs_schedule(processes, quantum=None):
    return nonpreemptive_schedule(processes, 'fcfs')


def metrics(process):
    turnaround = process.completion_time - process.arrival_time
    waiting = turnaround - process.burst_time
    response = process.start_time - process.arrival_time
    return waiting, turnaround, response


def averages(processes):
    total_waiting = 0
    total_turnaround = 0
    total_response = 0
    for process in processes:
        waiting, turnaround, response = metrics(process)
        total_waiting += waiting
        total_turnaround += turnaround
        total_response += response
    count = len(processes)
    return total_waiting / count, total_turnaround / count, total_response / count


def sjf_schedule(processes, quantum=None):
    return nonpreemptive_schedule(processes, 'sjf')


def round_robin_schedule(processes, quantum=None):
    if quantum is None:
        quantum = 4
    pending = sorted(processes, key=arrival_order)
    ready = []
    timeline = []
    time = 0

    while pending or ready:
        if not ready and pending and pending[0].arrival_time > time:
            time = pending[0].arrival_time
        while pending and pending[0].arrival_time <= time:
            ready.append(pending.pop(0))

        process = ready.pop(0)
        time = run_process(process, time, min(quantum, process.remaining_time), timeline)
        while pending and pending[0].arrival_time <= time:
            ready.append(pending.pop(0))
        if process.remaining_time > 0:
            ready.append(process)
    return timeline


def effective_priority(process, time):
    return process.priority - (time - process.arrival_time) // 5


def priority_schedule(processes, quantum=None):
    return nonpreemptive_schedule(processes, 'priority')


def mlfq_schedule(processes, quantum=None):
    if quantum is None:
        quantum = 4
    quanta = [quantum, quantum * 2, quantum * 4]
    queues = [[], [], []]
    pending = sorted(processes, key=arrival_order)
    used = {}
    for process in processes:
        used[process.pid] = 0
    timeline = []
    time = 0
    next_boost = 50

    while pending or queues[0] or queues[1] or queues[2]:
        if not queues[0] and not queues[1] and not queues[2] and pending and pending[0].arrival_time > time:
            time = pending[0].arrival_time
            next_boost = (time // 50 + 1) * 50

        while pending and pending[0].arrival_time <= time:
            queues[0].append(pending.pop(0))

        if time == next_boost:
            for level in (1, 2):
                while queues[level]:
                    queues[0].append(queues[level].pop(0))
            for process in queues[0]:
                used[process.pid] = 0
            next_boost += 50

        for level in range(3):
            if queues[level]:
                break
        process = queues[level].pop(0)
        start = time
        duration = min(process.remaining_time, quanta[level] - used[process.pid], next_boost - time)
     
        if level > 0 and pending:
            duration = min(duration, pending[0].arrival_time - time)
        time = run_process(process, time, duration, timeline)
        used[process.pid] += duration

        if process.remaining_time == 0:
            action = f'Finishes at t={time}'
        elif time == next_boost:
            queues[level].insert(0, process)
            action = 'Priority boost to Q0'
        elif used[process.pid] == quanta[level]:
            new_level = min(level + 1, 2)
            used[process.pid] = 0
            queues[new_level].append(process)
            action = f'Full quantum; moves to Q{new_level}'
        else:
            queues[level].insert(0, process)
            action = 'Interrupted by higher-priority arrival'
        process.queue_events.append((start, process.pid, level, action))
    return timeline


def print_results(processes, timeline, algorithm):
    if algorithm == 'mlfq':
        print(f'{"Time":<8}{"PID":<8}{"Queue":<8}Action')
        events = []
        for process in processes:
            for event in process.queue_events:
                events.append(event)
        events.sort()
        for time, pid, level, action in events:
            print(f'{time:<8}{pid:<8}{"Q" + str(level):<8}{action}')
        print()
    print(f'{"PID":<8}{"Arrival":<9}{"Burst":<8}{"Priority":<10}{"Start":<8}{"Completion":<13}{"Waiting":<10}{"Turnaround":<13}Response')
    for process in processes:
        waiting, turnaround, response = metrics(process)
        print(f'{process.pid:<8}{process.arrival_time:<9}{process.burst_time:<8}{process.priority:<10}{process.start_time:<8}{process.completion_time:<13}{waiting:<10}{turnaround:<13}{response}')
    print('Timeline:', end='')
    for pid, start, end in timeline:
        print(f' {pid}({start}-{end})', end='')
    print()
    waiting, turnaround, response = averages(processes)
    print(f'Average Waiting Time:    {waiting:.2f}')
    print(f'Average Turnaround Time: {turnaround:.2f}')
    print(f'Average Response Time:   {response:.2f}')


def main():
    algorithms = {
        'fcfs': ('FCFS', fcfs_schedule),
        'sjf': ('SJF', sjf_schedule),
        'rr': ('Round Robin', round_robin_schedule),
        'priority': ('Priority', priority_schedule),
        'mlfq': ('MLFQ', mlfq_schedule)
    }
    parser = argparse.ArgumentParser(description='CPU scheduling simulator')
    parser.add_argument('--workload', required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--algo', choices=algorithms)
    mode.add_argument('--compare', action='store_true')
    parser.add_argument('--quantum', type=int, default=4)
    args = parser.parse_args()
    if args.quantum <= 0:
        parser.error('Quantum must be positive')
    try:
        read_workload(args.workload)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    if args.compare:
        print(f'{"Algorithm":<16}{"Avg Waiting":<15}{"Avg Turnaround":<17}Avg Response')
        for name, schedule in algorithms.values():
            processes = read_workload(args.workload)
            schedule(processes, args.quantum)
            waiting, turnaround, response = averages(processes)
            print(f'{name:<16}{waiting:<15.2f}{turnaround:<17.2f}{response:.2f}')
    else:
        processes = read_workload(args.workload)
        name, schedule = algorithms[args.algo]
        timeline = schedule(processes, args.quantum)
        print_results(processes, timeline, args.algo)


if __name__ == '__main__':
    main()
