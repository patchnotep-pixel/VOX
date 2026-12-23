"""Direct IP connection. No relay, no automatic firewall changes."""
import asyncio
import ipaddress
import os
import secrets
import ssl
import sys
import urllib.request

def public_v4(value):
    try:
        addr=ipaddress.IPv4Address(value)
        if addr.is_global and not addr.is_multicast and not addr.is_reserved:
            return str(addr)
    except (ValueError,TypeError):
        pass
    return None

def get_public():
    forced=os.environ.get('VOX_PUBLIC_IP','').strip()
    if forced:
        if not public_v4(forced):
            raise ValueError('VOX_PUBLIC_IP에는 포트 없이 공인 IPv4만 입력해 줘.')
        return forced
    if os.getenv('VOX_LITE')=='1':
        return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for url in ('https://api.ipify.org','https://checkip.amazonaws.com/'):
        try:
            with opener.open(url,timeout=3) as r:
                value=public_v4(r.read(64).decode('ascii').strip())
                if value: return value
        except (OSError,ValueError):
            continue
    return None

class Router:
    """Only an explicit M in the local terminal can request a short lease."""
    def __init__(self):
        self.device=None
        self.wan=None
        self.local=None
        self.name='VOX-'+secrets.token_hex(4)
        self.owned={}

    def inspect(self,addresses):
        try:
            sys.path.append('/usr/lib/python3/dist-packages')
            import miniupnpc
            client=miniupnpc.UPnP()
            client.discoverdelay=850
            if not client.discover(): return
            client.selectigd()
            lan=str(ipaddress.IPv4Address(client.lanaddr))
            if lan not in addresses: return
            wan=str(ipaddress.IPv4Address(client.externalipaddress()))
            self.local,self.wan,self.device=lan,wan,client
        except Exception:
            return

    def mine(self,entry,inside):
        return bool(entry and entry[0]==self.local and int(entry[1])==inside and entry[2]==self.name)

    def open(self,public,outside,inside):
        if not self.device or not public or public!=self.wan or not public_v4(self.wan):
            print('공유기 WAN을 확인할 수 없어. 수동 전달 규칙을 사용해 줘.')
            return False
        try:
            entry=self.device.getspecificportmapping(outside,'TCP')
            if entry and not (outside in self.owned and self.mine(entry,inside)):
                if entry[0]==self.local and int(entry[1])==inside:
                    print(f'기존 TCP {outside} 전달 규칙을 그대로 사용해.')
                    return True
                print(f'TCP {outside}에 다른 규칙이 있어. 변경하지 않았어.')
                return False
            if not self.device.addportmapping(outside,'TCP',self.local,inside,self.name,'',1800):
                raise RuntimeError()
            self.owned[outside]=inside
            if not self.mine(self.device.getspecificportmapping(outside,'TCP'),inside): raise RuntimeError()
            print(f'✓ 임시 포트 설정  TCP {outside} → {self.local}:{inside}')
            return True
        except Exception:
            print(f'자동 설정 확인 실패. TCP {outside} → {self.local}:{inside} 전달 여부를 확인해 줘.')
            return False

    def close(self,outside):
        if outside not in self.owned: return
        inside=self.owned[outside]
        try:
            if self.mine(self.device.getspecificportmapping(outside,'TCP'),inside):
                if not self.device.deleteportmapping(outside,'TCP'): raise RuntimeError()
            self.owned.pop(outside,None)
        except Exception:
            print(f'공유기에서 임시 TCP {outside} 규칙이 해제됐는지 확인해 줘.')

async def local_check(addr,host):
    """Verify through the actual VOX listener without depending on NAT loopback."""
    ctx=ssl.create_default_context()
    try:
        reader,writer=await asyncio.wait_for(asyncio.open_connection(
            '127.0.0.1',1234,ssl=ctx,server_hostname=addr),5)
        try:
            writer.write(('GET / HTTP/1.1\r\nHost: '+host+'\r\nConnection: close\r\n\r\n').encode())
            await writer.drain()
            data=await asyncio.wait_for(reader.read(),5)
            return data.startswith(b'HTTP/1.1 200') and b'<title>VOX</title>' in data
        finally:
            writer.close()
            await writer.wait_closed()
    except (OSError,asyncio.TimeoutError):
        return False
