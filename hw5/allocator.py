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

        self.check()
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


    def stats(self):
        used = 0
        for start, size in self.allocated.values():
            used += size

        free = 0
        largest = 0
        for start, size in self.free_list:
            free += size
            if size > largest:
                largest = size

        fragmentation = 0
        if free > 0:
            fragmentation = (1 - largest / free) * 100

        return used, free, largest, len(self.free_list), fragmentation

    def memory_map(self):
        blocks = []
        for name, (start, size) in self.allocated.items():
            blocks.append((start, size, name))
        for start, size in self.free_list:
            blocks.append((start, size, "FREE"))
        blocks.sort()
        return blocks

    def check(self):
        end = 0
        for start, size, name in self.memory_map():
            assert start == end and size > 0
            end = start + size
        assert end == self.size


def main():
    try:
        size = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
        allocator = Allocator(size)
    except ValueError as error:
        print("Error:", error)
        return

    while True:
        try:
            command = input("alloc> ").strip()
        except EOFError:
            break

        if command == "":
            continue

        args = command.split()

        try:
            if args[0] == "exit":
                break

            elif args[0] == "alloc" and len(args) == 3:
                size = int(args[2])
                start = allocator.alloc(args[1], size)
                print(f"{args[1]}: {size} bytes at [{start}-{start + size})")

            elif args[0] == "free" and len(args) == 2:
                allocator.free(args[1])
                print(f"{args[1]} freed")

            elif args[0] == "policy" and len(args) == 2:
                allocator.set_policy(args[1])
                print(f"policy: {allocator.policy}-fit")

            elif args[0] == "stats" and len(args) == 1:
                used, free, largest, holes, fragmentation = allocator.stats()
                print(f"pool {allocator.size}   used {used}   free {free}   holes {holes}")
                print(f"largest hole {largest}   fragmentation {fragmentation:.1f}%")
                print("free list:", end=" ")
                for start, size in allocator.free_list:
                    print(f"[{start}-{start + size})", end=" ")
                print()

            elif args[0] == "map" and len(args) == 1:
                for start, size, name in allocator.memory_map():
                    print(f"[{start}-{start + size}) {size} bytes {name}")

            else:
                print("Commands: alloc <name> <size>, free <name>, policy <first|best|worst>, stats, map, exit")

        except ValueError as error:
            print("Error:", error)


if __name__ == "__main__":
    main()
