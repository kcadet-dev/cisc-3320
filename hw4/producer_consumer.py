import threading
import multiprocessing
import queue
import time


def producer(producer_id, buffer, item_count, verbose):
    for i in range(item_count):
        item = (producer_id, i)
        if verbose:
            try:
                buffer.put_nowait(item)
            except queue.Full:
                print(f"[producer {producer_id}] buffer full - waiting", flush=True)
                buffer.put(item)
                print(f"[producer {producer_id}] resumed", flush=True)
            print(f"[producer {producer_id}] produced {item}, buffer size: {buffer.qsize()}", flush=True)
        else:
            buffer.put(item)


def consumer(consumer_id, buffer, results, workload, verbose):
    while True:
        item = buffer.get()

        if item is None:
            if verbose:
                print(f"[consumer {consumer_id}] received stop signal - exiting", flush=True)
            break

        if verbose:
            print(f"[consumer {consumer_id}] consumed {item}, buffer size: {buffer.qsize()}", flush=True)

        if workload == "io":
            time.sleep(0.01)
        else:
            total = 0
            for i in range(200000):
                total += i * i

        results.put(item)


def run(mode, workload, producer_count=3, consumer_count=3,
        capacity=2, item_count=10, verbose=False):
    start = time.perf_counter()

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

    expected = set()
    for p in range(1, producer_count + 1):
        for i in range(item_count):
            expected.add((p, i))

    if len(consumed) != len(expected) or set(consumed) != expected:
        raise RuntimeError("Missing or duplicate items")

    remaining = buffer.qsize()
    if remaining != 0:
        raise RuntimeError("Buffer is not empty")

    if mode == "multiprocessing":
        buffer.close()
        buffer.join_thread()
        results.close()
        results.join_thread()

    elapsed = time.perf_counter() - start
    print(f"{mode}, {workload}: {len(consumed)} items consumed, "
          f"all workers finished, {remaining} items left, {elapsed:.4f} seconds")
    return elapsed


if __name__ == "__main__":
    print("testing:")
    run("threading", "io", 2, 2, 2, 3, True)
    run("multiprocessing", "io", 2, 2, 2, 3, True)

    print("\nComparison:")
    for workload in ["io", "cpu"]:
        run("threading", workload)
        run("multiprocessing", workload)
