from pathlib import Path
import json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from simulator import *

class MeshSystemTests(unittest.TestCase):
 def ready(self):
  n=Network();self.assertTrue(n.until(lambda:len(n.gw.nodes)==5 and all(e.joined for e in n.nodes.values()),160))
  self.assertTrue(n.until(lambda:all(e.acked for e in n.nodes.values()),100));return n
 def test_five_end_relay_nodes_join_three_hops(self):
  n=self.ready();self.assertEqual(set(n.gw.nodes),{2,3,4,5,6})
  self.assertTrue(any(r['node']==4 and r['hops']==3 for r in n.gw.telemetry))
  self.assertTrue(all(n.nodes[i].acks for i in n.nodes))
 def test_lost_data_ack_retry_crosses_same_relays(self):
  n=self.ready();dropped=[]
  def drop(a,b,m):
   if a==1 and m.kind==ACK and m.dst==4 and not dropped:dropped.append(m.seq);return True
   return False
  n.drop=drop;n.nodes[4].sample_at=n.now;before=n.nodes[4].acked
  self.assertTrue(n.until(lambda:n.nodes[4].acked>before and n.nodes[4].retry_events,90))
  seq=n.nodes[4].acks[-1]['seq']
  self.assertEqual(sum(r['node']==4 and r['seq']==seq for r in n.gw.telemetry),1)
  self.assertGreater(n.nodes[3].engine.stats['forwarded'],0)
 def test_failed_relay_recovered_by_retry_before_expiry(self):
  n=self.ready()
  n.nodes[4].engine.static_route(1,3,3);n.nodes[3].engine.static_route(1,2,2)
  n.online.remove(2);n.nodes[4].sample_at=n.now;start=n.now;before=n.nodes[4].acked
  self.assertTrue(n.until(lambda:n.nodes[4].acked>before,44))
  self.assertLess(n.now-start,45);self.assertTrue(n.nodes[4].retry_events)
  self.assertTrue(any(r['tx']==6 and r['src']==4 and r['kind']==DATA and r['attempt'] for r in n.raw_trace))
 def test_control_retry_is_idempotent(self):
  n=self.ready();dropped=[]
  def drop(a,b,m):
   if a==4 and m.kind==ACK and not dropped:dropped.append(m.seq);return True
   return False
  n.drop=drop;before=n.nodes[4].applied;m=n.gw.control(4,INTERVAL,60000)
  self.assertTrue(n.until(lambda:m.seq in n.gw.results,90));self.assertEqual(n.gw.results[m.seq]['status'],0)
  self.assertEqual(n.nodes[4].applied,before+1);self.assertEqual(n.gw.results[m.seq]['attempts'],2)
 def test_heartbeat_keeps_slow_sensor_online(self):
  n=self.ready();m=n.gw.control(4,INTERVAL,600000)
  self.assertTrue(n.until(lambda:m.seq in n.gw.results,60));n.run(150)
  self.assertTrue(n.gw.nodes[4]['online']);self.assertTrue(any(r['event']=='heartbeat' and r['node']==4 for r in n.event_log))
 def test_node_offline_detected(self):
  n=self.ready();n.online.remove(4);n.run(96)
  self.assertFalse(n.gw.nodes[4]['online']);self.assertNotIn(4,n.gw.engine.routes)
 def test_new_node_joins_without_restarting_network(self):
  n=Network();n.online.remove(6)
  self.assertTrue(n.until(lambda:len(n.gw.nodes)==4,180));n.online.add(6)
  self.assertTrue(n.until(lambda:len(n.gw.nodes)==5,180))
 def test_node_restart_registers_new_boot(self):
  n=self.ready();old=n.gw.nodes[4]['boot'];n.nodes[4]=Endpoint(n,4,END,boot=9004)
  self.assertTrue(n.until(lambda:n.gw.nodes.get(4,{}).get('boot')==9004 and n.nodes[4].acked,180))
  self.assertNotEqual(old,n.gw.nodes[4]['boot'])
 def test_gateway_restart_nodes_rejoin_automatically(self):
  n=self.ready();old=n.gw.epoch;n.gw.close();n.radio=RadioFake(n)
  n.gw=Gateway(n.cfg,n.log,with_debug=False,radio=n.radio,clock=lambda:n.now)
  self.assertTrue(n.until(lambda:len(n.gw.nodes)==5 and all(e.joined and e.epoch==n.gw.epoch for e in n.nodes.values()),240))
  self.assertNotEqual(old,n.gw.epoch)
 def test_unicast_changes_only_selected_node(self):
  n=self.ready();before={i:e.applied for i,e in n.nodes.items()};m=n.gw.control(4,STATUS)
  self.assertTrue(n.until(lambda:m.seq in n.gw.results,60))
  self.assertEqual(n.nodes[4].applied,before[4]+1)
  self.assertTrue(all(e.applied==before[i]for i,e in n.nodes.items()if i!=4))
 def test_relay_sleep_rejected(self):
  n=self.ready();m=n.gw.control(3,SLEEP,5000)
  self.assertTrue(n.until(lambda:m.seq in n.gw.results,60));self.assertEqual(n.gw.results[m.seq]['status'],2)
 def test_group_key_cannot_forge_application_data(self):
  n=self.ready();e=n.nodes[4];count=len(n.gw.telemetry)
  msg=Message(e.engine.net,4,e.engine.boot,e.engine.seq+1,4,1,e.engine.boot,e.engine.seq+1,DATA,flags=1)
  e.engine.send(1,DATA,app_seal(bytes([0xa5])*16,msg,pack(n.gw.epoch,8)+bytes(19)),1)
  n.run(3)
  self.assertTrue(any(r['event']=='application_auth_rejected' and r['node']==4 for r in n.event_log))
 def test_retry_budget_and_rejoin_when_all_paths_lost(self):
  n=self.ready();n.links[4]=set();n.links[3].discard(4);n.nodes[4].sample_at=n.now;before=n.nodes[4].failed
  self.assertTrue(n.until(lambda:n.nodes[4].failed>before,80));self.assertFalse(n.nodes[4].joined)
  self.assertLessEqual(n.nodes[4].attempts,3)
 def test_restore_link_recovers_after_outage(self):
  n=self.ready();n.online.remove(3);n.run(100);n.online.add(3)
  self.assertTrue(n.until(lambda:all(n.gw.nodes.get(i,{}).get('online')for i in (3,4,5)) and all(n.nodes[i].joined for i in (3,4,5)),240))
 def test_topology_links_from_authenticated_heartbeat(self):
  n=self.ready();m=n.gw.control(4,INTERVAL,600000);n.until(lambda:m.seq in n.gw.results,60);n.run(36)
  links=n.gw.snapshot()['links']
  self.assertTrue(any({r['a'],r['b']}=={3,4} and r['evidence']=='authenticated_heartbeat_report' for r in links))
 def test_recent_retired_boot_cannot_reenter_replay_window(self):
  key=bytes(range(16));raws=[];e=Engine(2,0x2601,key,raws.append,lambda m,d:None,boot=200)
  receiver=Engine(1,0x2601,key,lambda b:None,lambda m,d:None,role=GATEWAY,boot=100)
  e.hello();historical=raws[-1];receiver.receive(historical);e.boot=201;e.hello();receiver.receive(raws[-1]);receiver.receive(historical)
  self.assertEqual(receiver.stats['retired_replay'],1)
 def test_same_attempt_does_not_loop_but_new_attempt_forwards(self):
  n=self.ready();before=len(n.raw_trace);e=n.nodes[4]
  msg=e.engine.send(1,DATA,b'test');n.run(2);e.engine.resend(msg);n.run(2)
  forwards=[r for r in n.raw_trace[before:]if r['tx']==3 and r['src']==4 and r['seq']==msg.seq]
  self.assertEqual(len([r for r in forwards if r['attempt']==0]),1)
  self.assertEqual(len([r for r in forwards if r['attempt']==1]),1)
 def test_rewrapped_old_data_does_not_keep_offline_node_alive(self):
  n=self.ready();key=bytes.fromhex(n.cfg['network_key'])
  old=next(decode(key,n.cfg['network_id'],raw)for sender,raw in n.frames if sender==4 and decode(key,n.cfg['network_id'],raw).kind==DATA)
  n.online.remove(4);n.run(96);self.assertFalse(n.gw.nodes[4]['online']);before=n.gw.nodes[4]['last_seen']
  n.nodes[3].engine.transmit(replace(old,hops=1,ttl=5,next=BROADCAST,attempt=2));n.run(2)
  self.assertFalse(n.gw.nodes[4]['online']);self.assertEqual(n.gw.nodes[4]['last_seen'],before)
 def test_lost_accept_retries_same_join_and_blocks_premature_control(self):
  n=Network();drops=[]
  def drop(a,b,m):
   if a==1 and m.kind==ACCEPT and m.dst==4 and not drops:drops.append(m.seq);return True
   return False
  n.drop=drop
  self.assertTrue(n.until(lambda:4 in n.gw.nodes,60))
  self.assertFalse(n.gw.nodes[4]['online'])
  with self.assertRaises(ValueError):n.gw.control(4,STATUS)
  self.assertTrue(n.until(lambda:n.nodes[4].joined and n.gw.nodes[4]['online'],120))

if __name__=='__main__':unittest.main(verbosity=2)
