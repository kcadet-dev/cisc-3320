# HW6 - File System

Run using python3 filesystem.py.
The disk is saved to disk.img on exit and loaded again
when the program is restarted.

## Design

The disk is a 65536 byte bytearray with 256 blocks of
256 bytes each and 64 inodes.

Block 0: Superblock
Block 1: Inode bitmap
Block 2: Data bitmap
Blocks 3-18: Inode table
Blocks 19-255: Data blocks

Each inode has 10 direct pointers and one indirect
pointer that can hold another 64 block addresses.
The maximum file size is 18944 bytes.

The lowest available inode and block numbers are used
first. Space is checked before writing to prevent
partially completed operations. Paths must be absolute
and names are limited to 28 bytes.

## Commands

mkdir /docs
write /docs/a.txt hello
ls /docs
cat /docs/a.txt
stat /docs/a.txt
fsstat
check
exit

Restart the program and run cat /docs/a.txt to verify
that the file was saved.

## Results

Using the lecture example, the program gave the expected block and
inode counts. The 3000 byte file used 12 data blocks
and one indirect block. Going from 2560 to 2561 bytes did need two more blocks
instead of one because of the indirect pointer there.
The files were still there  after restarting and all error cases left the disk unchanged.
