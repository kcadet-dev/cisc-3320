# PyShell OS

CISC 3320 - Operating Systems
Kevins Cadet

## Overview

This project combines HW2 through HW6 into one shell written in Python. PyShell runs on Linux and supports job control, CPU scheduling, concurrency, memory management and a basic file system

## Requirements

- Linux
- Python 3

## How to run

From the repo:

```
cd project
python3 pyshell.py
```

The project will automatically creates disk.img if it does not already exist

## Example commands

### Job control

```
sleep 30 &
jobs
stop 1
bg 1
kill 1
fg 1
jobs
```

Replace the job ID with the one shown in the shell

### CPU scheduling

```
policy priority
submit -p 3 echo third
submit -p 1 echo first
submit -p 2 echo second
schedule
```
The scheduler also supports FCFS using `policy fcfs`

### Concurrency

```
pipeline printf hello | wc -c
pipeline yes | head -n 2
```

### Memory management

```
sleep 30 &
memstat
kill [job ID]
fg [job ID]
memstat
```

### File system

```
echo hello
fsstat
ls /
ls /logs
cat /logs/jobN.txt
```

### Persistence

```
alias hi echo hello
hi
history
exit
```

Restart PyShell using `python3 pyshell.py`, then run:

```
history
alias
hi
ls /logs
```

The history, aliases and previous job logs should still show up after

## Testing

```
python3 -u test_project.py
```

## Limitations

- Only FCFS and priority scheduling are supported
- Each job has a 512-byte output buffer
- Pipelines are limited to two commands
- The virtual disk has a fixed size

## References

CISC 3320 lecture slides, HW2-HW6 and term project slides
