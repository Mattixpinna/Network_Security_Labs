from scapy.all import rdpcap
from scapy.layers.bluetooth4LE import BTLE
from scapy.layers.bluetooth import ATT_Hdr, ATT_Handle_Value_Notification

pcap_file = './capture-7.pcap'
packets = rdpcap(pcap_file)

access_address = 0x2ab08576
opcode = 0x1b
handle = 0x002d

filtered = [p for p in packets if p.haslayer(BTLE) and p[BTLE].access_addr == access_address and p.haslayer(ATT_Hdr) and p[ATT_Hdr].opcode == opcode and p[ATT_Handle_Value_Notification].gatt_handle == handle]

fragments = {}
for packet in filtered:
    value = bytes(packet.value)
    seq = int.from_bytes(value[:2], 'little')
    fragments[seq] = value[2:]

data = b''.join(fragments[i] for i in sorted(fragments))
print(data.decode())
