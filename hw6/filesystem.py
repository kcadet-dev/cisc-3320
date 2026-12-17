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

    def free_count(self):
        count = 0
        for block in range(DATA_START, NUM_BLOCKS):
            if not self.get_bit(2, block):
                count += 1
        return count

    def check_space(self, parent, new_inode, blocks_needed, reusable=0):
        if new_inode:
            available = False
            for i in range(NUM_INODES):
                if not self.get_bit(1, i):
                    available = True
                    break
            if not available:
                raise ValueError('no free inodes')
            if self.free_slot(parent) is None:
                if len(self.data_blocks(parent)) == 10:
                    raise ValueError('directory full')
                blocks_needed += 1
        if blocks_needed > self.free_count() + reusable:
            raise ValueError('disk full')

    def mkdir(self, path):
        parent, name, entry = self.parent_entry(path)
        if entry is not None:
            raise ValueError('exists')
        self.check_space(parent, True, 1)
        inode = self.allocate_inode()
        block = self.allocate_block()
        self.write_inode(inode, 2, 0, [block])
        self.add_entry(parent, name, inode)

    def write(self, path, data):
        if isinstance(data, str):
            data = data.encode('utf-8')
        if len(data) > MAX_FILE_SIZE:
            raise ValueError('file too large')
        parent, name, entry = self.parent_entry(path)
        count = (len(data) + BLOCK_SIZE - 1) // BLOCK_SIZE
        needed = count + (1 if count > 10 else 0)
        reusable = 0
        if entry is not None:
            inode = entry[0]
            if self.read_inode(inode)[0] != 1:
                raise ValueError('not a file')
            reusable = len(self.data_blocks(inode))
            if self.read_inode(inode)[3] != 0:
                reusable += 1
        self.check_space(parent, entry is None, needed, reusable)

        if entry is None:
            inode = self.allocate_inode()
        else:
            self.release_blocks(inode)

        blocks = []
        for i in range(count):
            block = self.allocate_block()
            blocks.append(block)
            start = block * BLOCK_SIZE
            chunk = data[i * BLOCK_SIZE:(i + 1) * BLOCK_SIZE]
            self.disk[start:start + len(chunk)] = chunk

        indirect = 0
        if count > 10:
            indirect = self.allocate_block()
            pointers = blocks[10:] + [0] * (64 - len(blocks[10:]))
            struct.pack_into('<64I', self.disk, indirect * BLOCK_SIZE, *pointers)
        self.write_inode(inode, 1, len(data), blocks[:10], indirect)
        if entry is None:
            self.add_entry(parent, name, inode)

    def cat(self, path):
        inode = self.lookup(path)
        kind, size, direct, indirect = self.read_inode(inode)
        if kind != 1:
            raise ValueError('not a file')
        data = bytearray()
        for block in self.data_blocks(inode):
            start = block * BLOCK_SIZE
            data.extend(self.disk[start:start + BLOCK_SIZE])
        return bytes(data[:size])

    def ls(self, path):
        result = []
        for name, inode, start in self.entries(self.lookup(path)):
            kind, size, direct, indirect = self.read_inode(inode)
            if kind == 2:
                name += '/'
            result.append((name, size))
        return result

    def rm(self, path):
        parent, name, entry = self.parent_entry(path)
        if entry is None:
            raise ValueError('not found')
        inode, start = entry
        if self.read_inode(inode)[0] == 2 and self.entries(inode):
            raise ValueError('directory not empty')
        self.release_blocks(inode)
        self.set_bit(1, inode, False)
        self.write_inode(inode, 0, 0, [])
        self.disk[start:start + 32] = bytes(32)

    def stat(self, path):
        inode = self.lookup(path)
        kind, size, direct, indirect = self.read_inode(inode)
        return inode, 'file' if kind == 1 else 'directory', size, self.data_blocks(inode), indirect

    def fsstat(self):
        files = 0
        dirs = 0
        for i in range(NUM_INODES):
            if self.get_bit(1, i):
                if self.read_inode(i)[0] == 1:
                    files += 1
                else:
                    dirs += 1
        return files + dirs, NUM_BLOCKS - DATA_START - self.free_count(), files, dirs

    def check(self):
        seen = set(range(DATA_START))
        for inode in range(NUM_INODES):
            if self.get_bit(1, inode):
                blocks = self.data_blocks(inode)
                indirect = self.read_inode(inode)[3]
                if indirect != 0:
                    blocks.append(indirect)
                for block in blocks:
                    if block < DATA_START or block >= NUM_BLOCKS or block in seen:
                        return False
                    seen.add(block)
        marked = set()
        for block in range(NUM_BLOCKS):
            if self.get_bit(2, block):
                marked.add(block)
        return seen == marked

    def save(self, filename):
        with open(filename, 'wb') as f:
            f.write(self.disk)

    def load(self, filename):
        with open(filename, 'rb') as f:
            data = f.read()
        if len(data) != NUM_BLOCKS * BLOCK_SIZE:
            raise ValueError('invalid disk image size')
        if struct.unpack_from('<7I', data, 0) != SUPERBLOCK:
            raise ValueError('invalid disk image layout')
        old_disk = self.disk
        self.disk = bytearray(data)
        try:
            if not self.check():
                raise ValueError('inconsistent disk image')
        except (ValueError, struct.error):
            self.disk = old_disk
            raise ValueError('inconsistent disk image')


def main():
    fs = FileSystem()
    filename = sys.argv[1] if len(sys.argv) > 1 else 'disk.img'
    if os.path.exists(filename):
        try:
            fs.load(filename)
        except (OSError, ValueError) as error:
            print('error:', error)
            return

    while True:
        try:
            command = input('fs> ').strip()
            if not command:
                continue
            args = command.split(maxsplit=2)
            if args[0] == 'exit':
                fs.save(filename)
                break
            elif args[0] == 'mkdir':
                fs.mkdir(args[1])
            elif args[0] == 'write':
                fs.write(args[1], args[2] if len(args) == 3 else '')
            elif args[0] == 'cat':
                print(fs.cat(args[1]).decode('utf-8', errors='replace'))
            elif args[0] == 'ls':
                for name, size in fs.ls(args[1]):
                    print(f'{name:<20} {size}')
            elif args[0] == 'rm':
                fs.rm(args[1])
            elif args[0] == 'stat':
                inode, kind, size, blocks, indirect = fs.stat(args[1])
                print(f'inode {inode}  {kind}  size {size}  blocks {blocks}')
                if indirect:
                    print(f'indirect block: {indirect}, total blocks: {len(blocks) + 1}')
            elif args[0] == 'fsstat':
                inodes, blocks, files, dirs = fs.fsstat()
                print(f'inodes {inodes}/64 used, {64-inodes} free   data blocks {blocks}/237 used, {237-blocks} free   files {files}  dirs {dirs}')
            elif args[0] == 'save':
                fs.save(args[1] if len(args) > 1 else filename)
            elif args[0] == 'load':
                fs.load(args[1] if len(args) > 1 else filename)
            elif args[0] == 'mkfs':
                fs.mkfs()
            elif args[0] == 'check':
                print('consistent' if fs.check() else 'inconsistent')
            else:
                print('unknown command')
        except EOFError:
            fs.save(filename)
            break
        except IndexError:
            print('error: missing argument')
        except (ValueError, OSError) as error:
            print('error:', error)


if __name__ == '__main__':
    main()
