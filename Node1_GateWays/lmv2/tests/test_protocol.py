import sys, unittest
from pathlib import Path
from dataclasses import replace
from collections import deque
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from protocol import *

class CodecTests(unittest.TestCase):
    def setUp(self):
        self.key=bytes(range(16))
        self.msg=Message(0x2601,2,0x1122334455667788,1,2,1,0x1122334455667788,1,DATA,data=b'TEST_01')
    def test_known_crc(self):self.assertEqual(crc16(b'123456789'),0x29b1)
    def test_all_payload_lengths(self):
        for n in range(MAX_PAYLOAD+1):
            msg=replace(self.msg,data=bytes(range(n)))
            self.assertEqual(decode(self.key,msg.net,encode(self.key,msg)),msg)
    def test_oversize(self):
        with self.assertRaises(PacketError):encode(self.key,replace(self.msg,data=bytes(192)))
    def test_every_bit_corruption(self):
        raw=encode(self.key,self.msg)
        for i in range(len(raw)*8):
            bad=bytearray(raw);bad[i//8]^=1<<(i%8)
            with self.assertRaises(PacketError):decode(self.key,self.msg.net,bytes(bad))
    def test_repaired_crc_does_not_forge_auth(self):
        raw=bytearray(encode(self.key,self.msg));raw[HEADER]^=1;raw[-2:]=pack(crc16(raw[:-2]),2)
        with self.assertRaisesRegex(PacketError,'auth'):decode(self.key,self.msg.net,bytes(raw))
    def test_wrong_network(self):
        with self.assertRaisesRegex(PacketError,'network'):decode(self.key,0x2602,encode(self.key,self.msg))
    def test_all_truncations(self):
        raw=encode(self.key,self.msg)
        for i in range(len(raw)):
            with self.assertRaises(PacketError):decode(self.key,self.msg.net,raw[:i])
    def test_pairwise_protects_against_group_member(self):
        pair=bytes(range(16,32));sealed=replace(self.msg,data=app_seal(pair,self.msg,b'private'))
        outer=decode(self.key,self.msg.net,encode(self.key,sealed))
        self.assertEqual(app_open(pair,outer),b'private')
        with self.assertRaises(PacketError):app_open(self.key,outer)
        with self.assertRaises(PacketError):app_open(pair,replace(outer,src=3))
    def test_mutable_hops_preserve_origin_auth(self):
        pair=bytes(range(16,32));sealed=replace(self.msg,data=app_seal(pair,self.msg,b'private'))
        forwarded=replace(sealed,tx=3,tx_boot=99,tx_seq=7,ttl=5,hops=1)
        self.assertEqual(app_open(pair,decode(self.key,self.msg.net,encode(self.key,forwarded))),b'private')
    def test_sequence_never_wraps(self):
        engine=Engine(2,0x2601,self.key,lambda b:None,lambda m,d:None)
        engine.seq=MAX_SEQ
        with self.assertRaisesRegex(PacketError,'nonce_exhausted'):engine.send(1,DATA,b'')

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.bus=deque();self.deliveries=[];self.links={1:{2,5},2:{1,3},3:{2,4,5},4:{3},5:{1,3}}
        self.online=set(range(1,6));self.engines={}
        for i in range(1,6):
            self.engines[i]=Engine(i,0x2601,bytes(range(16)),lambda b,i=i:self.bus.append((i,b)),
                 lambda m,d,i=i:self.deliveries.append((i,m,d)),role=GATEWAY if i==1 else RELAY,boot=100+i)
            self.engines[i].tick(0)
    def pump(self):
        count=0
        while self.bus:
            sender,b=self.bus.popleft();count+=1
            self.assertLess(count,200,'unbounded forwarding')
            for dest in self.links[sender]&self.online:
                if sender in self.online:self.engines[dest].receive(b)
        return count
    def data(self):return [x for x in self.deliveries if x[0]==1 and x[1].kind==DATA and not x[2]]
    def test_three_hop_and_bounded_flood(self):
        self.engines[4].send(1,DATA,b'test');count=self.pump()
        self.assertEqual(len(self.data()),1);self.assertEqual(self.data()[0][1].hops+1,3);self.assertLess(count,20)
    def test_relay_failure_and_alternate_path(self):
        self.engines[4].send(1,DATA,b'one');self.pump();self.online.remove(2)
        for e in self.engines.values():e.tick(46)
        self.engines[4].send(1,DATA,b'two');self.pump();self.assertEqual(len(self.data()),2)
        self.assertEqual(self.engines[1].routes[4]['next'],5)
    def test_origin_duplicate_is_not_new_measurement(self):
        msg=self.engines[4].send(1,DATA,b'one');self.pump();self.engines[4].resend(msg);self.pump()
        self.assertEqual(len(self.data()),1);self.assertGreater(self.engines[1].stats['duplicate'],0)
    def test_end_node_does_not_forward(self):
        self.engines[3].role=END;self.engines[4].send(1,DATA,b'one');self.pump();self.assertFalse(self.data())
    def test_ttl_halts_forwarding(self):
        m=self.engines[4].send(1,DATA,b'one');self.bus.clear();self.engines[4].transmit(replace(m,ttl=1));self.pump()
        self.assertFalse(self.data());self.assertEqual(self.engines[3].stats['ttl_drop'],1)
    def test_unauthorized_member(self):
        e=Engine(7,0x2601,bytes(range(16)),lambda b:self.bus.append((7,b)),lambda m,d:None)
        raw=encode(e.key,Message(0x2601,7,107,1,7,1,107,1,DATA,data=b'test'))
        self.engines[1].receive(raw);self.assertEqual(self.engines[1].stats['member'],1)
    def test_out_of_order_window(self):
        w=Window();self.assertTrue(w.accept(70));self.assertTrue(w.accept(68));self.assertFalse(w.accept(68));self.assertFalse(w.accept(1))
    def test_broadcast_is_delivered_once_per_receiver(self):
        self.engines[4].send(BROADCAST,HEARTBEAT,b'hello');self.pump()
        for i in (1,2,3,5):self.assertEqual(sum(d[0]==i and not d[2] for d in self.deliveries),1)

if __name__=='__main__':unittest.main(verbosity=2)
