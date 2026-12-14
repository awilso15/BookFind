"""Narrow fallback reader for supplied Snappy, flat, optional Parquet v1 pages only. Prefer PyArrow. Not a general Parquet implementation."""
import struct,io,sys,ctypes
from thrift.transport.TTransport import TMemoryBuffer
from thrift.protocol.TCompactProtocol import TCompactProtocol
from thrift.Thrift import TType as T

def read(p,t):
 if t==T.STRUCT:
  d={};p.readStructBegin()
  while True:
   _,typ,i=p.readFieldBegin()
   if typ==T.STOP:break
   d[i]=read(p,typ);p.readFieldEnd()
  p.readStructEnd();return d
 if t in (T.LIST,T.SET):
  typ,n=p.readListBegin();a=[read(p,typ) for _ in range(n)];p.readListEnd();return a
 if t==T.MAP:
  a,b,n=p.readMapBegin();d={read(p,a):read(p,b) for _ in range(n)};p.readMapEnd();return d
 return {T.BOOL:p.readBool,T.BYTE:p.readByte,T.I16:p.readI16,T.I32:p.readI32,T.I64:p.readI64,T.DOUBLE:p.readDouble,T.STRING:p.readBinary}[t]()
def parse(buf):
 b=TMemoryBuffer(buf);p=TCompactProtocol(b);x=read(p,T.STRUCT);return x,b.cstringio_buf.tell()
def footer(f):
 f.seek(-8,2);n,magic=struct.unpack('<I4s',f.read(8));assert magic==b'PAR1';f.seek(-8-n,2);return parse(f.read(n))[0]
lib=ctypes.CDLL('libsnappy.so.1');lib.snappy_uncompress.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t)]
def decompress(b,n):
 out=ctypes.create_string_buffer(n);nn=ctypes.c_size_t(n);assert lib.snappy_uncompress(b,len(b),out,ctypes.byref(nn))==0 and nn.value==n;return out.raw
def varint(b,i):
 n=0;s=0
 while True:
  v=b[i];i+=1;n|=(v&127)<<s
  if v<128:return n,i
  s+=7
def hybrid(b,w,n):
 i=0;out=[]; mask=(1<<w)-1
 while len(out)<n:
  h,i=varint(b,i)
  if h&1:
   groups=h>>1; ln=groups*w; start=i;i+=ln
   for j in range(groups):
    v=int.from_bytes(b[start+j*w:start+(j+1)*w],'little');out.extend((v>>(k*w))&mask for k in range(8))
  else:
   ln=(w+7)//8;v=int.from_bytes(b[i:i+ln],'little');i+=ln;out.extend([v]*(h>>1))
 return out[:n]
def plain(b,t,n):
 if t==1:return list(struct.unpack_from('<'+'i'*n,b))
 assert t==6
 out=[];i=0
 for _ in range(n):
  k=struct.unpack_from('<I',b,i)[0];i+=4;out.append(b[i:i+k]);i+=k
 assert i==len(b),(i,len(b));return out
def col(f,m,name):
 c=next(c[3] for c in m[4][0][1] if c[3][3]==[name.encode()]);assert c[4]==1
 pos=c.get(11,c[9]);end=pos+c[7];dictionary=None;total=0
 while pos<end:
  f.seek(pos);h,sz=parse(f.read(min(65536,end-pos)));f.seek(pos+sz);b=decompress(f.read(h[3]),h[2]);pos+=sz+h[3]
  if h[1]==2:dictionary=plain(b,c[1],h[7][1]);continue
  assert h[1]==0,h[1];n=h[5][1];enc=h[5][2];ln=struct.unpack_from('<I',b)[0];defs=hybrid(b[4:4+ln],1,n);b=b[4+ln:];nn=sum(defs)
  if enc==8: values=[dictionary[k] for k in hybrid(b[1:],b[0],nn)]
  elif enc==0:values=plain(b,c[1],nn)
  else:raise ValueError(enc)
  it=iter(values);yield from (next(it) if v else None for v in defs);total+=n
 assert pos==end and total==c[5],(pos,end,total,c[5])
