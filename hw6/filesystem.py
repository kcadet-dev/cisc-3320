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

    def data_blocks(self, inode):
        kind, size, direct, indirect = self.read_inode(inode)
        blocks = []
        for block in direct:
            if block != 0:
                blocks.append(block)
        if indirect != 0:
            pointers = struct.unpack_from('<64I', self.disk,
                                          indirect * BLOCK_SIZE)
            for block in pointers:
                if block != 0:
                    blocks.append(block)
        return blocks

    def release_blocks(self, inode):
        blocks = self.data_blocks(inode)
        indirect = self.read_inode(inode)[3]
        if indirect != 0:
            blocks.append(indirect)
        for block in blocks:
            self.set_bit(2, block, False)
            self.clear_block(block)

    def entries(self, inode):
        if self.read_inode(inode)[0] != 2:
            raise ValueError('not a directory')
        entries = []
        for block in self.data_blocks(inode):
            for offset in range(0, BLOCK_SIZE, 32):
                start = block * BLOCK_SIZE + offset
                name, child = struct.unpack_from('<28sI', self.disk, start)
                name = name.rstrip(b'\0')
                if name:
                    entries.append((name.decode('utf-8'), child, start))
        return entries

    def parts(self, path):
        if not path.startswith('/'):
            raise ValueError('absolute path required')
        parts = []
        for name in path.split('/'):
            if name:
                parts.append(name)
        for name in parts:
            if name in ('.', '..') or '\0' in name:
                raise ValueError('invalid name')
            if len(name.encode('utf-8')) > 28:
                raise ValueError('name too long')
        return parts

    def find_entry(self, parent, name):
        for entry_name, inode, start in self.entries(parent):
            if entry_name == name:
                return inode, start
        return None

    def lookup(self, path):
        inode = 0
        for name in self.parts(path):
            entry = self.find_entry(inode, name)
            if entry is None:
                raise ValueError('not found')
            inode = entry[0]
        return inode

    def parent_entry(self, path):
        parts = self.parts(path)
        if not parts:
            raise ValueError('cannot modify root')
        parent = self.lookup('/' + '/'.join(parts[:-1]))
        return parent, parts[-1], self.find_entry(parent, parts[-1])

    def free_slot(self, parent):
        for block in self.data_blocks(parent):
            for offset in range(0, BLOCK_SIZE, 32):
                start = block * BLOCK_SIZE + offset
                if self.disk[start:start + 28] == bytes(28):
                    return start
        return None

    def add_entry(self, parent, name, inode):
        start = self.free_slot(parent)
        if start is None:
            kind, size, direct, indirect = self.read_inode(parent)
            blocks = self.data_blocks(parent)
            if len(blocks) == 10:
                raise ValueError('directory full')
            block = self.allocate_block()
            blocks.append(block)
            self.write_inode(parent, kind, size, blocks)
            start = block * BLOCK_SIZE
        struct.pack_into('<28sI', self.disk, start, name.encode('utf-8'), inode)
