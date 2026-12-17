import sys


class Allocator:
    def __init__(self, size=1000):
        if size <= 0:
            raise ValueError("Pool size must be positive")

        self.size = size
        self.free_list = [(0, size)]
        self.allocated = {}
        self.freed = set()
        self.policy = "first"

    def alloc(self, name, size):
        if name in self.allocated:
            raise ValueError("Name already allocated")
        if size <= 0:
            raise ValueError("Size must be positive")

        chosen = -1

        for i in range(len(self.free_list)):
            start, length = self.free_list[i]

            if length < size:
                continue

            if chosen == -1:
                chosen = i
            elif self.policy == "best" and length < self.free_list[chosen][1]:
                chosen = i
            elif self.policy == "worst" and length > self.free_list[chosen][1]:
                chosen = i

            if self.policy == "first":
                break

        if chosen == -1:
            raise ValueError("Out of memory")

        start, length = self.free_list[chosen]
        self.allocated[name] = (start, size)
        self.freed.discard(name)

        if length == size:
            del self.free_list[chosen]
        else:
            self.free_list[chosen] = (start + size, length - size)

        return start


    def free(self, name):
        if name in self.freed:
            raise ValueError("Double free")
        if name not in self.allocated:
            raise ValueError("Unknown name")

        start, size = self.allocated.pop(name)
        self.freed.add(name)
        self.free_list.append((start, size))
        self.free_list.sort()

        merged = []

        for address, length in self.free_list:
            if merged:
                previous_start, previous_size = merged[-1]
                if previous_start + previous_size == address:
                    merged[-1] = (previous_start, previous_size + length)
                    continue

            merged.append((address, length))

        self.free_list = merged
        return start, size

    def set_policy(self, policy):
        if policy not in ("first", "best", "worst"):
            raise ValueError("Policy must be first, best or worst")
        self.policy = policy
