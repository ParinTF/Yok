"""Temporary: which Docker transports lose output once stdin has closed?"""
import os, subprocess, sys, time
hosts = sys.argv[1:]
for host in hosts:
    env = {**os.environ, "DOCKER_HOST": host}
    def docker(*args, stdin=None):
        r = subprocess.run(["docker", *args], input=stdin, capture_output=True, env=env, stdin=None if stdin is not None else subprocess.DEVNULL)
        return r.returncode, r.stdout[:60], r.stderr[:120]
    print("HOST", host)
    code, name, err = docker("run", "-d", "--rm", "python:3.13-slim", "sleep", "300"); print("run", code, err)
    c = name.decode().strip()
    print("exec -i cat         ", docker("exec", "-i", c, "cat", stdin=b"hello"))
    print("exec -i slow output ", docker("exec", "-i", c, "bash", "-c", "cat > /tmp/x; sleep 1; echo late", stdin=b"hello"))
    print("exec -i empty stdin ", docker("exec", "-i", c, "bash", "-c", "sleep 1; echo late", stdin=b""))
    print("exec without -i     ", docker("exec", c, "bash", "-c", "sleep 1; echo late"))
    print("exec -i exit code   ", docker("exec", "-i", c, "bash", "-c", "cat > /tmp/x; sleep 1; exit 7", stdin=b"hello"))
    print("exec -i quoting     ", docker("exec", c, "bash", "-c", 'printf "%s|" "a b" \'c "d"\' "$1"\necho "x\\y"', "yok", "arg 1"))
    docker("rm", "-f", c)
