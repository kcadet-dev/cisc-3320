import threading
import multiprocessing
import queue
import time


def producer(producer_id, buffer, item_count, verbose):
    for i in range(item_count):
        item = (producer_id, i)
        buffer.put(item)


def consumer(consumer_id, buffer, results, workload, verbose):
    while True:
        item = buffer.get()

        if item is None:
            break

        results.put(item)

def run(mode, workload, producer_count=3, consumer_count=3,
        capacity=2, item_count=10, verbose=False):

    if mode == "threading":
        buffer = queue.Queue(maxsize=capacity)
        results = queue.Queue()
        worker = threading.Thread
    else:
        buffer = multiprocessing.Queue(maxsize=capacity)
        results = multiprocessing.Queue()
        worker = multiprocessing.Process

    producers = []
    consumers = []

    for i in range(consumer_count):
        task = worker(target=consumer,
                      args=(i + 1, buffer, results, workload, verbose))
        consumers.append(task)
        task.start()

    for i in range(producer_count):
        task = worker(target=producer,
                      args=(i + 1, buffer, item_count, verbose))
        producers.append(task)
        task.start()

    for task in producers:
        task.join()

    for task in consumers:
        buffer.put(None)

    consumed = []
    for i in range(producer_count * item_count):
        consumed.append(results.get())

    for task in consumers:
        task.join()

    if mode == "multiprocessing":
        buffer.close()
        buffer.join_thread()
        results.close()
        results.join_thread()

    print(f"{mode}: {len(consumed)} items consumed")

