# AI-assisted reference implementation based on the course project and HW2-HW6.
# Review, adapt and acknowledge assistance according to course requirements.
import os
import shlex
import signal
import threading
import queue
import time

from allocator import Allocator
from filesystem import FileSystem

POOL_SIZE = 4096
BUFFER_SIZE = 512


class Job:
    def __init__(self, pid, command, background):
        self.pid = pid
        self.command = command
        self.background = background
        self.status = "Queued"
        self.priority = 0
        self.submitted = time.monotonic()
        self.started = None
        self.finished = None
        self.thread = None
        self.address = None


# Based on HW2's fork/exec pattern. Pipe descriptors redirect output.
def launch(args, input_fd, output_fd, close_fds, capture_error=False):
    pid = os.fork()

    if pid == 0:
        try:
            os.setsid()
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            os.dup2(input_fd, 0)
            os.dup2(output_fd, 1)
            if capture_error:
                os.dup2(output_fd, 2)
            for fd in close_fds:
                if fd > 2:
                    os.close(fd)
            os.execvp(args[0], args)
        except OSError:
            os.write(2, b"pysh: could not execute command\n")
            os._exit(1)
        os._exit(1)

    return pid


class Shell:
    def __init__(self, image):
        self.jobs = {}
        self.next_job_id = 1
        self.pending = []
        self.policy = "fcfs"
        self.lock = threading.RLock()
        self.allocator = Allocator(POOL_SIZE)
        self.memory = bytearray(POOL_SIZE)
        self.fs = FileSystem()
        self.image = os.path.abspath(image)

        if os.path.exists(self.image):
            self.fs.load(self.image)

        for path in ("/logs", "/etc"):
            if self.fs.find_entry(0, path[1:]) is None:
                self.fs.mkdir(path)

        for path in ("/history", "/etc/aliases"):
            try:
                self.fs.lookup(path)
            except ValueError:
                self.fs.write(path, b"")

        self.aliases = {}
        for line in self.fs.cat("/etc/aliases").decode().splitlines():
            name, command = line.split("=", 1)
            self.aliases[name] = command

        for name, size in self.fs.ls("/logs"):
            if name.startswith("job") and name.endswith(".txt"):
                number = name[3:-4]
                if number.isdigit() and int(number) >= self.next_job_id:
                    self.next_job_id = int(number) + 1
        self.fs.save(self.image)

    def record(self, command):
        with self.lock:
            history = self.fs.cat("/history").decode()
            history += command + "\n"
            while len(history.encode()) > 8000:
                history = history.split("\n", 1)[1]
            self.fs.write("/history", history)
            self.fs.save(self.image)

    def new_job(self, command, background, priority=0):
        # Only the command loop assigns job IDs.
        job = Job(None, command, background)
        job.priority = priority
        with self.lock:
            job_id = self.next_job_id
            self.jobs[job_id] = job
            self.next_job_id += 1
        return job_id

    def start(self, job_id):
        with self.lock:
            job = self.jobs[job_id]
            args = shlex.split(job.command)
            if not args:
                job.status = "Failed"
                return
            try:
                job.address = self.allocator.alloc(str(job_id), BUFFER_SIZE)
            except ValueError as error:
                job.status = "Failed"
                print(f"[{job_id}] Error: {error}")
                return

            read_fd, write_fd = os.pipe()
            null_fd = os.open(os.devnull, os.O_RDONLY)
            try:
                job.pid = launch(args, null_fd, write_fd,
                                 [read_fd, write_fd, null_fd], True)
            except OSError as error:
                os.close(read_fd)
                self.allocator.free(str(job_id))
                job.status = "Failed"
                print(f"[{job_id}] Error: {error}")
                return
            finally:
                os.close(write_fd)
                os.close(null_fd)

            job.started = time.monotonic()
            job.status = "Running"
            job.thread = threading.Thread(target=self.finish,
                                          args=(job_id, read_fd))
            print(f"[{job_id}] {job.pid} {job.command}")
            job.thread.start()

    def finish(self, job_id, read_fd):
        job = self.jobs[job_id]
        length = 0
        truncated = False
        # Read all output so a full pipe never prevents a child from exiting.
        try:
            while True:
                data = os.read(read_fd, 256)
                if not data:
                    break
                with self.lock:
                    count = min(len(data), BUFFER_SIZE - length)
                    start = job.address + length
                    self.memory[start:start + count] = data[:count]
                    length += count
                    if count < len(data):
                        truncated = True
        finally:
            os.close(read_fd)

        # Exactly one thread waits for each ordinary child.
        pid, status = os.waitpid(job.pid, 0)
        with self.lock:
            job.finished = time.monotonic()
            code = os.waitstatus_to_exitcode(status)
            output = bytes(self.memory[job.address:job.address + length])
            self.allocator.free(str(job_id))
            job.status = "Done" if code == 0 else f"Exit {code}"
            if truncated:
                output += b"\n[output truncated]\n"
            log = f"{job.command}\nexit: {code}\n".encode() + output
            try:
                self.fs.write(f"/logs/job{job_id}.txt", log)
                self.fs.save(self.image)
            except (OSError, ValueError) as error:
                print("Log error:", error)
            if output:
                print(output.decode(errors="replace").rstrip())

    def send_signal(self, job_id, sig, status):
        with self.lock:
            job = self.jobs[job_id]
            if job.pid is None or job.finished is not None:
                print("Job is not running")
                return
            try:
                os.killpg(job.pid, sig)
            except ProcessLookupError:
                # Child may not yet have finished setsid(), or may have exited.
                try:
                    os.kill(job.pid, sig)
                except ProcessLookupError:
                    return
            job.status = status

    def foreground(self, job_id):
        with self.lock:
            job = self.jobs[job_id]
            stopped = job.status == "Stopped"
        if stopped:
            self.send_signal(job_id, signal.SIGCONT, "Running")
        if job.thread is not None:
            while job.thread.is_alive():
                time.sleep(0.01)
            job.thread.join()

    def submit(self, command, priority):
        if not shlex.split(command):
            raise ValueError("missing command")
        job_id = self.new_job(command, True, priority)
        with self.lock:
            self.pending.append(job_id)
        print(f"Queued [{job_id}] {command}")

    def schedule_worker(self):
        while True:
            with self.lock:
                if not self.pending:
                    return
                chosen = 0
                if self.policy == "priority":
                    for i in range(1, len(self.pending)):
                        first = self.jobs[self.pending[chosen]]
                        other = self.jobs[self.pending[i]]
                        if other.priority < first.priority:
                            chosen = i
                job_id = self.pending.pop(chosen)
                self.start(job_id)
            self.foreground(job_id)

    def schedule(self):
        with self.lock:
            scheduled = self.pending[:]
        workers = []
        for i in range(2):
            worker = threading.Thread(target=self.schedule_worker)
            workers.append(worker)
            worker.start()
        try:
            for worker in workers:
                while worker.is_alive():
                    time.sleep(0.01)
                worker.join()
        except KeyboardInterrupt:
            with self.lock:
                self.pending.clear()
                for job_id in scheduled:
                    job = self.jobs[job_id]
                    if job.pid is None:
                        job.status = "Cancelled"
                    elif job.finished is None:
                        self.send_signal(job_id, signal.SIGKILL, "Terminating")
            for worker in workers:
                worker.join()
            raise
        for job_id in scheduled:
            job = self.jobs[job_id]
            if job.finished is not None:
                wait = job.started - job.submitted
                turnaround = job.finished - job.submitted
                print(f"[{job_id}] wait {wait:.3f}s turnaround {turnaround:.3f}s")

    def pipeline(self, command):
        left, separator, right = command.partition("|")
        if not separator or not left.strip() or not right.strip() or "|" in right:
            raise ValueError("usage: pipeline command | command")
        left_args = shlex.split(left)
        right_args = shlex.split(right)
        read_fd, write_fd = os.pipe()
        input_fd, output_fd = os.pipe()
        null_fd = os.open(os.devnull, os.O_RDONLY)
        fds = [read_fd, write_fd, input_fd, output_fd, null_fd]
        first = launch(left_args, null_fd, write_fd, fds)
        try:
            second = launch(right_args, input_fd, 1, fds)
        except OSError:
            for fd in fds:
                os.close(fd)
            os.kill(first, signal.SIGKILL)
            os.waitpid(first, 0)
            raise
        os.close(write_fd)
        os.close(input_fd)
        os.close(null_fd)
        buffer = queue.Queue(maxsize=2)
        stopped = threading.Event()

        def producer():
            try:
                while not stopped.is_set():
                    data = os.read(read_fd, 256)
                    if not data:
                        break
                    buffer.put(data)
            finally:
                os.close(read_fd)
                buffer.put(None)

        def consumer():
            try:
                while True:
                    data = buffer.get()
                    if data is None:
                        break
                    if not stopped.is_set():
                        try:
                            # At 256 bytes, a blocking pipe write is atomic.
                            os.write(output_fd, data)
                        except BrokenPipeError:
                            stopped.set()
            finally:
                os.close(output_fd)

        workers = [threading.Thread(target=producer),
                   threading.Thread(target=consumer)]
        for worker in workers:
            worker.start()
        try:
            for worker in workers:
                while worker.is_alive():
                    time.sleep(0.01)
                worker.join()
        except KeyboardInterrupt:
            for child in (first, second):
                try:
                    os.kill(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            for worker in workers:
                worker.join()
            os.waitpid(first, 0)
            os.waitpid(second, 0)
            raise
        pid, first_status = os.waitpid(first, 0)
        pid, second_status = os.waitpid(second, 0)
        print("Pipeline exit codes:", os.waitstatus_to_exitcode(first_status),
              os.waitstatus_to_exitcode(second_status))

    def memstat(self):
        with self.lock:
            for job_id, job in self.jobs.items():
                if job.pid is None or job.finished is not None:
                    continue
                try:
                    with open(f"/proc/{job.pid}/status") as f:
                        for line in f:
                            if line.startswith("VmRSS:") or line.startswith("VmSize:"):
                                print(job_id, job.pid, line.strip())
                except OSError:
                    pass
            used, free, largest, holes, frag = self.allocator.stats()
            print(f"Pool used {used} free {free} largest hole {largest} holes {holes} fragmentation {frag:.1f}%")

    def command(self, command):
        args = shlex.split(command)
        if not args:
            return True
        if args[0] in self.aliases:
            command = self.aliases[args[0]] + command[len(args[0]):]
            args = shlex.split(command)
        name = args[0]

        if name == "exit":
            return False
        elif name == "cd":
            os.chdir(args[1])
        elif name == "jobs":
            with self.lock:
                for job_id, job in self.jobs.items():
                    print(f"[{job_id}] {job.status} {job.command}")
        elif name == "fg":
            self.foreground(int(args[1]))
        elif name == "bg":
            self.send_signal(int(args[1]), signal.SIGCONT, "Running")
        elif name == "stop":
            self.send_signal(int(args[1]), signal.SIGSTOP, "Stopped")
        elif name == "kill":
            self.send_signal(int(args[1]), signal.SIGKILL, "Terminating")
        elif name == "submit":
            priority = 0
            rest = command.split(maxsplit=1)[1]
            if rest.startswith("-p "):
                flag, value, rest = rest.split(maxsplit=2)
                priority = int(value)
            self.submit(rest, priority)
        elif name == "policy":
            if args[1] not in ("fcfs", "priority"):
                raise ValueError("policy must be fcfs or priority")
            self.policy = args[1]
        elif name == "schedule":
            self.schedule()
        elif name == "pipeline":
            self.pipeline(command.split(maxsplit=1)[1])
        elif name == "memstat":
            self.memstat()
        elif name == "fsstat":
            with self.lock:
                inodes, blocks, files, dirs = self.fs.fsstat()
                print(f"Inodes {inodes}/64 used, {64-inodes} free; data blocks {blocks}/237 used, {237-blocks} free; files {files}, dirs {dirs}")
        elif name == "history":
            with self.lock:
                print(self.fs.cat("/history").decode().rstrip())
        elif name == "alias":
            if len(args) == 1:
                for key, value in self.aliases.items():
                    print(f"{key}={value}")
            else:
                key, value = command.split(maxsplit=2)[1:]
                if "=" in key:
                    raise ValueError("invalid alias name")
                updated = self.aliases.copy()
                updated[key] = value
                lines = []
                for key, value in updated.items():
                    lines.append(f"{key}={value}")
                with self.lock:
                    self.fs.write("/etc/aliases", "\n".join(lines))
                    self.fs.save(self.image)
                    self.aliases = updated
        elif name == "ls" and len(args) == 2 and args[1].startswith("/"):
            with self.lock:
                for item, size in self.fs.ls(args[1]):
                    print(item, size)
        elif name == "cat" and len(args) == 2 and args[1].startswith("/"):
            with self.lock:
                print(self.fs.cat(args[1]).decode(errors="replace").rstrip())
        else:
            background = command.endswith("&")
            if background:
                command = command[:-1].strip()
            job_id = self.new_job(command, background)
            self.start(job_id)
            if not background:
                self.foreground(job_id)
        return True

    def close(self):
        for job_id, job in self.jobs.items():
            if job.pid is not None and job.finished is None:
                self.send_signal(job_id, signal.SIGKILL, "Terminating")
        for job in self.jobs.values():
            if job.thread is not None:
                job.thread.join()
        with self.lock:
            self.fs.save(self.image)


def main():
    shell = Shell("disk.img")
    try:
        while True:
            try:
                command = input("pysh> ").strip()
                if not command:
                    continue
                try:
                    shell.record(command)
                except (OSError, ValueError) as error:
                    print("History error:", error)
                if not shell.command(command):
                    break
            except (ValueError, OSError, IndexError, KeyError) as error:
                print("Error:", error)
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        shell.close()


if __name__ == "__main__":
    main()

