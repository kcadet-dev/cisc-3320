import sys


class Allocator:
    def __init__(self, size=1000):
        if size <= 0:
            raise ValueError("Pool size must be positive")

        self.size = size
        self.free_list = [(0, size)]
        self.allocated = {}
        self.policy = "first"

    def alloc(self, name, size):
        if name in self.allocated:
            raise ValueError("Name already allocated")
        if size <= 0:
            raise ValueError("Size must be positive")

        chosen = -1

        for i in range(len(self.free_list)):
            start, length = self.free_list[i]

            if length >= size:
                chosen = i
                break

        if chosen == -1:
            raise ValueError("Out of memory")

        start, length = self.free_list[chosen]
        self.allocated[name] = (start, size)

        if length == size:
            del self.free_list[chosen]
        else:
            self.free_list[chosen] = (start + size, length - size)

        return start
