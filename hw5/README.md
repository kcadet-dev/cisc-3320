# HW5 - Memory Allocator

Run using python3 allocator.py.
The default pool size is 1000 bytes but can be changed
by running python3 allocator.py 2000.

## Design

Free blocks are stored in a list sorted by address and
allocated blocks are stored in a dictionary. Each block
stores its starting address and size. First fit chooses
the first available hole, best fit chooses the smallest
hole that fits and worst fit chooses the largest hole.
If two holes are the same size, the lower address is used.

Blocks are split when allocated and merged with neighboring
free blocks when freed. Exact fits just remove the hole.
The program also checks that blocks do not overlap and that
used memory and free memory is equal to the pool size.
Invalid requests are rejected without changing the pool.

Fragmentation = (1 - largest hole / total free) * 100
Fragmentation is 0 when there is no free memory.

## Results

First fit and best fit both had 7.4% fragmentation while
worst fit had 25.9%. And while all of them had 270 bytes of free memory, none
could allocate G's 260 bytes because the free memory
was split across separate holes,
