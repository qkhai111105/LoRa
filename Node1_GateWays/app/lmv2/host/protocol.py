"""Wire-compatible PC peer of firmware/app/mesh.c (private LoRa, not LoRaWAN)."""
from __future__ import annotations
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, replace
import binascii
import secrets
import time
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

MTU, HEADER, OVERHEAD, MAX_PAYLOAD = 242, 42, 52, 190
BROADCAST, MAX_TTL, MAX_SEQ = 0xFFFF, 6, 0xFFFFFF
END, RELAY, GATEWAY = 0, 1, 2
JOIN, CHALLENGE, CONFIRM, ACCEPT, DATA, ACK, CONTROL, HEARTBEAT, LEAVE, HELLO = range(1, 11)
PULSE, INTERVAL, SAMPLE, SLEEP, STATUS, SET_ROLE = range(1, 7)

def pack(value: int, length: int) -> bytes:
    return value.to_bytes(length, 'big')

def number(data: bytes) -> int:
    return int.from_bytes(data, 'big')

def crc16(data: bytes) -> int:
    return binascii.crc_hqx(data, 0xFFFF)

def app_aad_nonce(m):
    aad=b'LA\x02'+pack(m.net,2)+pack(m.src,2)+pack(m.dst,2)+bytes((m.kind,m.flags))
    nonce=pack(m.src,2)+pack(m.boot,8)+pack(m.seq,3)
    return aad,nonce

def app_seal(key, m, plain):
    if len(plain)>MAX_PAYLOAD-8:
        raise PacketError('application_size')
    aad,nonce=app_aad_nonce(m)
    return AESCCM(key,tag_length=8).encrypt(nonce,plain,aad)

def app_open(key, m):
    aad,nonce=app_aad_nonce(m)
    try:
        return AESCCM(key,tag_length=8).decrypt(nonce,m.data,aad)
    except Exception as exc:
        raise PacketError('application_auth') from exc

class PacketError(ValueError):
    pass

@dataclass
class Message:
    net: int
    tx: int
    tx_boot: int
    tx_seq: int
    src: int
    dst: int
    boot: int
    seq: int
    kind: int
    flags: int = 0
    ttl: int = MAX_TTL
    hops: int = 0
    next: int = BROADCAST
    data: bytes = b''
    attempt: int = 0

def valid(m: Message) -> bool:
    return (0 < m.tx < 16 and 0 < m.src < 16 and
            (0 < m.dst < 16 or m.dst == BROADCAST) and
            (0 < m.next < 16 or m.next == BROADCAST) and
            0 < m.boot < 1 << 64 and 0 < m.tx_boot < 1 << 64 and
            0 < m.seq <= MAX_SEQ and 0 < m.tx_seq <= MAX_SEQ and
            1 <= m.ttl <= MAX_TTL and 0 <= m.hops < MAX_TTL and
            m.hops + m.ttl <= MAX_TTL and 1 <= m.kind <= HELLO and 0 <= m.attempt <= 2 and
            m.flags in (0, 1) and len(m.data) <= MAX_PAYLOAD)

def encode(key: bytes, m: Message) -> bytes:
    if not valid(m):
        raise PacketError('header')
    h = (b'LM\x02' + pack(m.net, 2) + b'\x01' + pack(m.tx, 2) +
         pack(m.tx_boot, 8) + pack(m.tx_seq, 3) + pack(m.src, 2) +
         pack(m.dst, 2) + pack(m.boot, 8) + pack(m.seq, 3) +
         bytes((m.kind, m.flags, m.ttl, m.hops)) + pack(m.next, 2) + bytes((m.attempt,len(m.data))))
    assert len(h) == HEADER
    body = h + AESCCM(key, tag_length=8).encrypt(h[6:19], m.data, h)
    return body + pack(crc16(body), 2)

def decode(key: bytes, net: int, raw: bytes) -> Message:
    if not OVERHEAD <= len(raw) <= MTU:
        raise PacketError('size')
    if crc16(raw[:-2]) != number(raw[-2:]):
        raise PacketError('crc')
    if raw[:3] != b'LM\x02' or raw[5] != 1 or len(raw) != OVERHEAD + raw[41]:
        raise PacketError('header')
    if number(raw[3:5]) != net:
        raise PacketError('network')
    m = Message(net, number(raw[6:8]), number(raw[8:16]), number(raw[16:19]),
                number(raw[19:21]), number(raw[21:23]), number(raw[23:31]),
                number(raw[31:34]), raw[34], raw[35], raw[36], raw[37],
                number(raw[38:40]), bytes(raw[41]),attempt=raw[40])
    if not valid(m):
        raise PacketError('header')
    try:
        m.data = AESCCM(key, tag_length=8).decrypt(raw[6:19], raw[HEADER:-2], raw[:HEADER])
    except Exception as exc:
        raise PacketError('auth') from exc
    return m

class Window:
    def __init__(self):
        self.high = 0
        self.bits = 0

    def accept(self, seq: int) -> bool:
        if seq > self.high:
            shift = seq - self.high
            self.bits = 1 if shift >= 64 else ((self.bits << shift) | 1) & ((1 << 64) - 1)
            self.high = seq
            return True
        age = self.high - seq
        if age >= 64 or self.bits & (1 << age):
            return False
        self.bits |= 1 << age
        return True

class Engine:
    """Bounded flooding + reverse path learning; static routes are optional."""
    def __init__(self, node_id, net, key, emit, deliver, role=END, boot=None, allowed=(1,2,3,4,5,6)):
        self.id, self.net, self.key = node_id, net, key
        self.emit, self.deliver, self.role = emit, deliver, role
        self.boot = boot or secrets.randbits(64) or 1
        self.allowed = set(allowed)
        self.seq = 0
        self.routes = {}
        self.seen = OrderedDict()
        self.replay = {}
        self.retired = {}
        self.neighbors = {}
        self.stats = Counter()
        self.now = 0.0

    def tick(self, now=None):
        self.now = time.monotonic() if now is None else now
        for dest, route in list(self.routes.items()):
            if not route['fixed'] and self.now - route['seen'] >= 45:
                del self.routes[dest]
        for node,n in self.neighbors.items():
            if n['active'] and self.now-n['seen']>=45:
                n['active']=False
                self.stats['neighbor_lost']+=1
                self.routes={dst:r for dst,r in self.routes.items() if r['next']!=node}

    def static_route(self, dst, next_node, cost):
        if not 0<dst<16 or not 0<next_node<16 or next_node==self.id or not 1<=cost<=MAX_TTL:
            raise ValueError('invalid static route')
        self.routes[dst]=dict(next=next_node,cost=cost,fixed=True,seen=self.now)

    def invalidate(self, dst):
        via = self.routes.get(dst, {}).get('next')
        self.routes = {d:r for d,r in self.routes.items() if d != dst and (not via or r['next'] != via)}

    def next_hop(self, dst, previous=0):
        r = self.routes.get(dst)
        if r and r['next'] != previous:
            return r['next']
        self.stats['fallback'] += 1
        return BROADCAST

    def transmit(self, msg):
        if self.seq >= MAX_SEQ:
            raise PacketError('nonce_exhausted')
        self.seq += 1
        m = replace(msg, tx=self.id, tx_boot=self.boot, tx_seq=self.seq)
        self.emit(encode(self.key, m))
        self.stats['tx'] += 1
        return m

    def send(self, dst, kind, data=b'', flags=0):
        m = Message(self.net, self.id, self.boot, self.seq+1, self.id, dst,
                    self.boot, self.seq+1, kind, flags=flags,
                    next=self.next_hop(dst), data=data)
        return self.transmit(m)

    def resend(self, m):
        if m.attempt>=2:
            raise PacketError('retry_limit')
        m.attempt+=1
        self.stats['retry_flood']+=1
        return self.transmit(replace(m, ttl=MAX_TTL, hops=0, next=BROADCAST))

    def hello(self, uptime=0):
        m=Message(self.net,self.id,self.boot,self.seq+1,self.id,BROADCAST,
                  self.boot,self.seq+1,HELLO,ttl=1,data=bytes((self.role,))+pack(uptime,4))
        return self.transmit(m)

    def receive(self, raw):
        try:
            m = decode(self.key, self.net, raw)
        except PacketError as exc:
            self.stats[str(exc)] += 1
            return None
        if m.src not in self.allowed or m.tx not in self.allowed or m.src == self.id or m.tx == self.id:
            self.stats['member'] += 1
            return None
        if m.next not in (BROADCAST, self.id):
            return None
        if m.kind==HELLO and (m.src!=m.tx or m.ttl!=1 or m.hops or len(m.data)!=5 or m.data[0]>GATEWAY):
            self.stats['header']+=1
            return None
        session, window = self.replay.get(m.tx, (None, None))
        if session != m.tx_boot:
            retired=self.retired.setdefault(m.tx,deque(maxlen=4))
            if m.tx_boot in retired:
                self.stats['retired_replay']+=1
                self.stats['replay']+=1
                return None
            if session is not None:retired.append(session)
            window = Window()
            self.replay[m.tx] = m.tx_boot, window
        if not window.accept(m.tx_seq):
            self.stats['replay'] += 1
            return None
        self.stats['rx'] += 1
        neighbor=self.neighbors.setdefault(m.tx,dict(role=None))
        neighbor.update(active=True,boot=m.tx_boot,seen=self.now)
        if m.kind==HELLO:neighbor['role']=m.data[0]
        identity = m.src, m.boot, m.seq
        duplicate = identity in self.seen
        forward_new=not duplicate or m.attempt>self.seen[identity]
        if duplicate:self.stats['duplicate']+=1
        if forward_new:
            self.seen[identity]=m.attempt
            self.seen.move_to_end(identity)
            if len(self.seen)>64:self.seen.popitem(last=False)
        r = self.routes.get(m.src)
        if forward_new and (not r or (not r['fixed'] and (m.hops+1 < r['cost'] or r['next'] == m.tx or m.attempt))):
            self.routes[m.src] = dict(next=m.tx, cost=m.hops+1, fixed=False, seen=self.now)
        if not self.routes.get(m.tx, {}).get('fixed'):
            self.routes[m.tx] = dict(next=m.tx, cost=1, fixed=False, seen=self.now)
        if m.dst in (self.id, BROADCAST):
            self.stats['delivered'] += 1
            self.deliver(m, duplicate)
        if not forward_new or m.dst == self.id or self.role == END or m.kind==HELLO:
            return m
        if m.ttl <= 1 or m.hops >= MAX_TTL-1:
            self.stats['ttl_drop'] += 1
            return m
        self.transmit(replace(m, ttl=m.ttl-1, hops=m.hops+1, next=BROADCAST if m.attempt else self.next_hop(m.dst, m.tx)))
        self.stats['forwarded'] += 1
        return m
