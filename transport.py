"""Network addresses for the local desktop."""
import ipaddress as ip
import json, os, socket, subprocess

NETWORKS = [ip.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8')]
def private(addr):
    try:
        return any(ip.ip_address(addr) in n for n in NETWORKS)
    except ValueError:
        return False

def addresses():
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))  # route lookup, no packet is sent
            found.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        for dev in json.loads(subprocess.check_output(['ip','-j','-4','addr','show','up'],stderr=subprocess.DEVNULL)):
            if not dev['ifname'].startswith(('docker','br-','veth','lo')):
                found.extend(a['local'] for a in dev['addr_info'])
    except (ValueError,OSError,subprocess.SubprocessError):
        pass
    if os.getenv('VOX_IP'):
        found = [os.environ['VOX_IP']]
    valid=[]
    for a in found+['127.0.0.1']:
        try: addr=ip.IPv4Address(a)
        except ValueError: continue
        if not addr.is_multicast and not addr.is_unspecified and not addr.is_link_local:
            valid.append(str(addr))
    return list(dict.fromkeys(valid))

