import threading
import multiprocessing
import queue
import time


def producer(producer_id, buffer, item_count, verbose):
    for i in range(item_count):
        item = (producer_id, i)
        buffer.put(item)
