"""Revocable low-priority access to the existing foreground-first model queue."""
import time
class Expired(Exception):pass
class VisualJob:
 background=True
 def __init__(self,j,ttl,foreground=True):
  self.parent=j;self.deadline=time.monotonic()+ttl;self.foreground=foreground
  self.confirm=j.confirm;self.socket=None
 def check(self,*args):
  self.parent.check(self.foreground)
  if self.parent.voice_hold or time.monotonic()>self.deadline:raise Expired()
 def wait(self,t,*args):
  self.parent.wait(t,self.foreground);self.check()
 @property
 def net(self):return self.socket
 @net.setter
 def net(self,c):
  old=self.socket;self.socket=c
  if c is not None or self.parent.net is old:self.parent.net=c
 def abort(self):
  c=self.socket
  if c:
   try:c.sock.shutdown(2)
   except (OSError,AttributeError):pass
def attempt(fn,j,ttl,*a,foreground=True):
 import brain
 if not brain.ready():return None
 child=VisualJob(j,ttl,foreground)
 try:
  result=fn(child,*a);child.check()
  return result
 except Expired:return None
 finally:child.abort()

