"""Thu gọn mô hình nhận giọng cho app "Xanh24 Go! Cho ông bà" (android/mai/src/main/assets/voice.ort). Chỉ chạy lại khi đổi mô hình.

Gốc: 3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx (3D-Speaker CAM++, Apache 2.0), sha256 53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b,
tải từ huggingface.co/csukuangfj/speaker-embedding-models. Cố định 300 khung (3 giây), thay BatchNormalization bằng Mul + Add, trọng số int8, để bản
onnxruntime-mobile chạy được. Cần Python 3.12, onnxruntime==1.18.0, onnx==1.16.1, numpy<2. Sau đó:
  python -m onnxruntime.tools.convert_onnx_models_to_ort <thư mục có voice.onnx> --optimization_style Fixed
"""
import onnx,numpy as np,onnxruntime as o,collections,sys
from onnx import numpy_helper as h,helper
S='3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx';T=300
m=onnx.load(S)
d=m.graph.input[0].type.tensor_type.shape.dim; d[0].ClearField('dim_param');d[0].dim_value=1;d[1].ClearField('dim_param');d[1].dim_value=T
onnx.save(m,'fix.onnx')
so=o.SessionOptions();so.graph_optimization_level=o.GraphOptimizationLevel.ORT_ENABLE_BASIC;so.optimized_model_filepath='basic.onnx';o.InferenceSession('fix.onnx',so)
m=onnx.load('basic.onnx');g=m.graph
init={i.name:h.to_array(i) for i in g.initializer}
nodes=[];add={}
for n in g.node:
  if n.op_type=='BatchNormalization':
    s,b,me,v=[init[x].astype(np.float64) for x in n.input[1:5]];eps=next((a.f for a in n.attribute if a.name=='epsilon'),1e-5)
    k=s/np.sqrt(v+eps);c=b-me*k
    shp=None
    r=next((x for x in list(g.value_info) if x.name==n.input[0]),None)
    rank=len(r.type.tensor_type.shape.dim) if r else None
    n.name=n.name or n.output[0]
    add[n.output[0]]=(k,c); nodes.append(('BN',n)); continue
  nodes.append((0,n))
m2=onnx.shape_inference.infer_shapes(m);rk={x.name:len(x.type.tensor_type.shape.dim) for x in list(m2.graph.value_info)+list(m2.graph.input)+list(m2.graph.output)}
out=[]
for t,n in nodes:
  if t=='BN':
    k,c=add[n.output[0]];r=rk[n.input[0]];sh=[1,-1]+[1]*(r-2)
    A,B=n.output[0]+'_k',n.output[0]+'_c';init[A]=k.reshape(sh).astype(np.float32);init[B]=c.reshape(sh).astype(np.float32)
    out+= [helper.make_node('Mul',[n.input[0],A],[n.output[0]+'_m']),helper.make_node('Add',[n.output[0]+'_m',B],[n.output[0]])]
  else: out.append(n)
used={i for n in out for i in n.input}
pre=[];I=[]
for k,a in init.items():
  if k not in used: continue
  if a.dtype==np.float32 and a.size>2000:
    ax=tuple(range(1,a.ndim));sc=(np.abs(a).max(ax)/127).clip(1e-9).astype(np.float32);sh=[-1]+[1]*(a.ndim-1)
    I+=[h.from_array(np.round(a/sc.reshape(sh)).clip(-127,127).astype(np.int8),k+'_q'),h.from_array(sc,k+'_s'),h.from_array(np.zeros(len(sc),np.int8),k+'_z')]
    pre.append(helper.make_node('DequantizeLinear',[k+'_q',k+'_s',k+'_z'],[k],axis=0))
  else: I.append(h.from_array(a,k))
ng=helper.make_graph(pre+out,'campplus',g.input,g.output,I)
mm=helper.make_model(ng,opset_imports=[helper.make_opsetid('',13)]);mm.ir_version=8
onnx.checker.check_model(mm);onnx.save(mm,'voice.onnx')
print(collections.Counter(n.op_type for n in ng.node))
