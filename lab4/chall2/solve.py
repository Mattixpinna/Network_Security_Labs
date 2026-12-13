import socket, zlib, threading, sys

# key identified by analyzing the pcap file
KEY = bytes.fromhex("5f8fa92578f255e2aafe0c") 

CMD_HANDLE = 0x0033     
OP_UNLOCK  = 0x01       

_counter = 1000
_lock = threading.Lock()

# function to create the ciphered payload
def unlock(challenge):
    global _counter
    with _lock:
        c = _counter 
        _counter += 1
    pt = bytes([OP_UNLOCK]) + c.to_bytes(2, "little") + challenge  # byte 0-6
    pt += zlib.crc32(pt).to_bytes(4, "little")                     # byte 7-10
    return bytes(a ^ b for a, b in zip(pt, KEY))                   # XOR keystream

def handle(conn, addr):
    try:
        f = conn.makefile("rwb", buffering=0)
        line = f.readline().decode(errors="replace").strip()
        if not line.startswith("NOTIFY"): 
            return
        chal = bytes.fromhex(line.split()[-1].lower().removeprefix("0x"))
        frame = unlock(chal)
        out = f"WRITE 0x{CMD_HANDLE:04x} {frame.hex()}\n"
        f.write(out.encode())
    except Exception as e:
        print(f"{addr} error: {e}")
    finally:
        conn.close()


host = "0.0.0.0"
port = 9101
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind((host, port)) 
s.listen(5)
print(f"listening on {host}:{port}")
while True:
    conn, addr = s.accept()
    threading.Thread(target=handle, args=(conn, addr), daemon=True).start()



    