"""Frozen Windows entry point; all Python/serial/crypto/UI dependencies are bundled."""
from pathlib import Path
import os,sys,ctypes
if getattr(sys,'frozen',False):
 os.environ['TASK3_DATA_ROOT']=str(Path(sys.executable).resolve().parent/'Du_lieu_Mesh')
 if sys.stdout is None:sys.stdout=open(os.devnull,'w')
 if sys.stderr is None:sys.stderr=open(os.devnull,'w')
from dashboard import main
if __name__=='__main__':
 try:main()
 except Exception as e:
  if getattr(sys,'frozen',False):ctypes.windll.user32.MessageBoxW(None,str(e),'LoRa Mesh',0x10)
  else:raise
