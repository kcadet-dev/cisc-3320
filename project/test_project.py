# AI-assisted integration test reference. Run locally to obtain actual results.
import os
import tempfile
from pyshell import Shell

# Run with python3 -u test_project.py. Each run gets its own disk image.
for run in range(20):
    with tempfile.TemporaryDirectory() as directory:
        image = os.path.join(directory, 'disk.img')
        shell = Shell(image)
        shell.command('sleep 5 &')
        shell.command('stop 1')
        shell.command('bg 1')
        shell.command('kill 1')
        shell.command('fg 1')
        shell.command('policy priority')
        shell.command('submit -p 3 echo third')
        shell.command('submit -p 1 echo first')
        shell.command('submit -p 2 echo second')
        shell.command('schedule')
        assert shell.jobs[3].started <= shell.jobs[4].started <= shell.jobs[2].started
        shell.command('policy fcfs')
        shell.command('submit -p 3 echo one')
        shell.command('submit -p 1 echo two')
        shell.command('schedule')
        assert shell.jobs[5].started <= shell.jobs[6].started
        shell.command('pipeline printf hello | wc -c')
        shell.command('pipeline yes | head -n 2')
        shell.record('alias hi echo hello')
        shell.command('alias hi echo hello')
        shell.command('hi')
        assert shell.allocator.stats()[:4] == (0, 4096, 4096, 1)
        assert shell.fs.check()
        assert b'first' in shell.fs.cat('/logs/job3.txt')
        shell.close()
        try:
            os.waitpid(-1, os.WNOHANG)
            raise AssertionError('child process remains')
        except ChildProcessError:
            pass
        restarted = Shell(image)
        assert restarted.aliases['hi'] == 'echo hello'
        assert b'alias hi' in restarted.fs.cat('/history')
        assert b'hello' in restarted.fs.cat('/logs/job7.txt')
        assert restarted.next_job_id == 8
        restarted.close()
        print('PASS run', run + 1)
print('20/20 runs passed')

