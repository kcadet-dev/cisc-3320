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
