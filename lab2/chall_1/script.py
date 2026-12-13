from scapy.utils import RawPcapReader
from scapy.layers.l2 import Ether
from scapy.layers.inet import IP, TCP

pcap_file = './capture-7.pcap'
signature_file = './signature.fp'

OPTION_NAMES = {'MSS': 'mss', 'NOP': 'nop', 'WScale': 'ws', 'SAckOK': 'sok', 'Timestamp': 'ts', 'EOL': 'eol'}


def initial_ttl(ttl):
    # rounds the TTL to the nearest initial value
    for t in (32, 64, 128):
        if ttl <= t:
            return t
    return 255


def fingerprint(ip, tcp):
    # reconstructs the p0f signature of the SYN
    options = dict(tcp.options)
    olen = ip.ihl * 4 - 20

    names = []
    for name, _ in tcp.options:
        names.append(OPTION_NAMES.get(name, str(name)))
    layout = ','.join(names)

    quirks = []
    if ip.flags.DF:
        quirks.append('df')
        if ip.id != 0:
            quirks.append('id+')

    mss = options.get('MSS', 0)
    wscale = options.get('WScale', 0)
    return f"{ip.version}:{initial_ttl(ip.ttl)}:{olen}:{mss}:{tcp.window},{wscale}:{layout}:{','.join(quirks)}:0"


def parse_x_trace(payload):
    # search for "X-Trace:" in the payload
    for part in payload.split(b'X-Trace:')[1:]:
        words = part.split()
        if not words:
            continue
        number, dash, value = words[0].partition(b'-')
        if number.isdigit() and dash and value:
            return int(number), value.decode()
    return None


signature = None
with open(signature_file) as f:
    for line in f:
        if line.startswith('sig'):
            signature = line.split('=', 1)[1].strip()
            break

flows = set()      # connections (IP, port) with the signature
fragments = {}     # pieces of the flag

for raw, _ in RawPcapReader(pcap_file):
    packet = Ether(raw)
    if IP not in packet or TCP not in packet:
        continue

    ip = packet[IP]
    tcp = packet[TCP]
    flow = (ip.src, tcp.sport)

    # only pure SYN
    if tcp.flags == 'S':
        if fingerprint(ip, tcp) == signature:
            flows.add(flow)
    elif flow in flows:
        result = parse_x_trace(bytes(tcp.payload))
        if result:
            number, value = result
            fragments[number] = value

flag = ''
for n in sorted(fragments):
    flag += fragments[n]
print(f"Flag: netsec{{{flag}}}")