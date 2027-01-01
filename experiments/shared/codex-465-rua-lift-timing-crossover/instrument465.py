"""Clocked qualification instrument, NOT a model. Reads only calibration data and typed sensors."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from time import perf_counter_ns

H, N, AT = 8, 280, 120
PIXELS = 2*256*256*3


def need(ok):
    if not ok:
        raise ValueError('invalid calibration packet')


def intervention(role,writer):
    need(type(role) is int and role in range(4) and writer in ('brain','motor'))
    return 1 if (role in (0,3))==(writer=='brain') else 8


def truncate(tape,count):
    need(type(tape) is bytes and len(tape)==28*N and type(count) is int and count in (1,8))
    out = bytearray(tape)
    for t in range(AT,AT+count):
        need(tape[t*28+24:t*28+28]==struct.pack('<f',1.))
        out[t*28:t*28+24] = bytes(24)
    return bytes(out)


def reply(message, writer, library):
    t = perf_counter_ns()
    need(type(message) is bytes and 16+8+PIXELS+36<len(message)<=16+8+2048+PIXELS+36)
    tick,n = struct.unpack_from('<II',message,16)
    need(tick in range(0,N,H) and 0<n<=2048 and len(message)==24+n+PIXELS+36)
    text = message[24:24+n].decode('utf8')
    need(text in library)
    tape = library[text]
    need(len(tape)==28*N)
    state = struct.unpack('<9f',message[-36:])
    need(all(-10<k<10 for k in state) and .998<sum(k*k for k in state[3:7])<1.003)
    block = tape[28*tick:28*(tick+H)]
    header = sha256(message).digest()+bytes([0,int(writer=='brain' and tick!=AT)])
    return header+struct.pack('<Q',perf_counter_ns()-t)+block


def main():
    need(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and __debug__)
    folder = Path(__file__).resolve().parent
    writer, expected = sys.argv[1:]
    names = (folder/'labels').read_bytes()
    controls = (folder/'calibration.bin').read_bytes()
    need(sha256(names+controls).hexdigest()==expected and len(controls)==4*28*N)
    labels = json.loads(names)
    need(len(labels)==len(set(labels))==4)
    library = {name:truncate(controls[i*28*N:(i+1)*28*N],intervention(i,writer)) for i,name in enumerate(labels)}
    src,dst = sys.stdin.buffer,sys.stdout.buffer
    dst.write(sha256(writer.encode()+names+controls).digest())
    dst.flush()
    while True:
        raw = src.read(4)
        if not raw:
            break
        n, = struct.unpack('<I',raw)
        need(0<n<400000)
        payload = src.read(n)
        need(len(payload)==n)
        dst.write(reply(payload,writer,library))
        dst.flush()


if __name__=='__main__':
    main()
