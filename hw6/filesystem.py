import os
import struct
import sys

BLOCK_SIZE = 256
NUM_BLOCKS = 256
NUM_INODES = 64
INODE_SIZE = 64
DATA_START = 19
MAX_FILE_SIZE = 74 * BLOCK_SIZE
INODE_FORMAT = '<BI10II'
SUPERBLOCK = (BLOCK_SIZE, NUM_BLOCKS, NUM_INODES, 1, 2, 3, DATA_START)


class FileSystem:
    def __init__(self):
        self.mkfs()

    def mkfs(self):
        self.disk = bytearray(NUM_BLOCKS * BLOCK_SIZE)
        struct.pack_into('<7I', self.disk, 0, *SUPERBLOCK)
        for block in range(DATA_START):
            self.set_bit(2, block, True)
        root = self.allocate_inode()
        block = self.allocate_block()
        self.write_inode(root, 2, 0, [block])

    def get_bit(self, bitmap, number):
        index = bitmap * BLOCK_SIZE + number // 8
        return bool(self.disk[index] & (1 << (number % 8)))

    def set_bit(self, bitmap, number, used):
        index = bitmap * BLOCK_SIZE + number // 8
        mask = 1 << (number % 8)
        if used:
            self.disk[index] |= mask
        else:
            self.disk[index] &= ~mask

    def allocate_inode(self):
        for i in range(NUM_INODES):
            if not self.get_bit(1, i):
                self.set_bit(1, i, True)
                return i
        raise ValueError('no free inodes')

    def allocate_block(self):
        for i in range(DATA_START, NUM_BLOCKS):
            if not self.get_bit(2, i):
                self.set_bit(2, i, True)
                self.clear_block(i)
                return i
        raise ValueError('disk full')

    def clear_block(self, block):
        start = block * BLOCK_SIZE
        self.disk[start:start + BLOCK_SIZE] = bytes(BLOCK_SIZE)

    def read_inode(self, inode):
        start = 3 * BLOCK_SIZE + inode * INODE_SIZE
        values = struct.unpack_from(INODE_FORMAT, self.disk, start)
        return values[0], values[1], list(values[2:12]), values[12]

    def write_inode(self, inode, kind, size, direct, indirect=0):
        start = 3 * BLOCK_SIZE + inode * INODE_SIZE
        direct = direct + [0] * (10 - len(direct))
        self.disk[start:start + INODE_SIZE] = bytes(INODE_SIZE)
        struct.pack_into(INODE_FORMAT, self.disk, start,
                         kind, size, *direct, indirect)
