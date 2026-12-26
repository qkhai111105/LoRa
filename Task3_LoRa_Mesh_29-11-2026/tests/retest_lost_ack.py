"""Isolated repeat of P15 with a clean transaction; keeps the baseline evidence."""
from pathlib import Path
import json,re,sys,time,shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from gateway import Gateway,EventLog,ROOT
cfg=json.loads((ROOT/'host/provisioning.json').read_text());cfg['interval_ms']=60000
log=EventLog('isolated_ack_retry',quiet=True);gw=None
try:
 gw=Gateway(cfg,log);gw.configure();gw.suppress_ack=1;start=time.time()
 def matches():
  lines=[r['line']for r in log.rows if r['event']=='mcu'and r['t']>=start]
  return any('DATA_RETRY 'in s for s in lines)and any('DATA_ACK 'in s and re.search(r'attempts=[23] ',s)for s in lines)and any(r['event']=='data_duplicate'for r in log.rows)
 ok=gw.run_until(matches,100);gw.suppress_ack=0
 result=dict(name='P15_lost_ACK_retry_and_dedup_v2',passed=ok,mode='HARDWARE_TWO_RADIOS_ONE_RF_HOP',
             isolated_transaction=True,log=str(log.path),
             retry_and_ack_lines=[r['line']for r in log.rows if r['event']=='mcu'and ('DATA_RETRY 'in r['line']or'DATA_ACK 'in r['line'])])
 path=ROOT/'logs/hardware_task3_results.json';baseline=ROOT/'logs/hardware_task3_results_baseline.json'
 if not baseline.exists():shutil.copy2(path,baseline)
 summary=json.loads(path.read_text(encoding='utf-8'))
 summary['results']=[result if r['name']==result['name']else r for r in summary['results']]
 summary.update(passed=sum(r['passed']for r in summary['results']),total=len(summary['results']))
 path.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(result,ensure_ascii=False),flush=True)
 if not ok:raise RuntimeError('Isolated ACK retry failed')
finally:
 if gw:gw.close()
 log.close()
