#!/usr/bin/python3 -I
"""One local connection to an already qualified peer. No model, scene or scoring imports."""
import os
from pathlib import Path
import socket
import sys

SOCKET = 'participant.sock'


def check(ok):
    if not ok:
        raise ValueError('invalid or unfinished dialogue')


def copy_pairs(source,sink,outgoing,incoming):
    """Full writes through buffered binary streams. Neither endpoint may pipeline."""
    count = 0
    while line := source.readline(530001):
        check(count<48 and 1<len(line)<=530000 and line.endswith(b'\n'))
        check(outgoing.write(line)==len(line))
        outgoing.flush()
        reply = incoming.readline(4097)
        check(1<len(reply)<=4096 and reply.endswith(b'\n'))
        check(sink.write(reply)==len(reply))
        sink.flush()
        count += 1
    check(count>0)
    return count


def listener():
    # Organizer creates one new private directory per run. Never unlink or reuse its socket.
    st = Path.cwd().stat()
    check(st.st_uid==os.geteuid() and not st.st_mode & 0o077)
    sock = socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        sock.bind(SOCKET)
        sock.listen(1)
        sock.settimeout(600)
        return sock
    except BaseException:
        sock.close()
        raise


def serve(sock,process):
    """Organizer side, after independent warm-up. No retry even on a failed first connection."""
    with sock:
        client,_ = sock.accept()
    with client:
        client.settimeout(240)
        with client.makefile('rb') as src,client.makefile('wb') as dst:
            n = copy_pairs(src,dst,process.stdin,process.stdout)
            process.stdin.close()
            check(process.wait(timeout=50)==0 and process.stdout.read(1)==b'')
            dst.write(b'OK\n')
            dst.flush()
            return n


def relay():
    # This executable is the enrolled shim. It sees no model configuration.
    os.chdir(Path(__file__).resolve().parent)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as link:
        link.settimeout(55)
        link.connect(SOCKET)
        with link.makefile('rb') as src,link.makefile('wb') as dst:
            copy_pairs(sys.stdin.buffer,sys.stdout.buffer,dst,src)
            link.shutdown(socket.SHUT_WR)
            check(src.readline(4)==b'OK\n' and src.read(1)==b'')


if __name__=='__main__':
    relay()
