from pathlib import Path
import re
from datetime import datetime
import numpy as np
import onnxruntime as ort
from scipy import ndimage
from PIL import Image,ImageOps
class CornerReader:
    """Read only date/time and camera overlays. Other text is discarded."""
    def __init__(self):
        def load(n):
            opt=ort.SessionOptions();opt.intra_op_num_threads=2
            return ort.InferenceSession(str(Path(__file__).parent/'models'/n),opt,providers=['CPUExecutionProvider'])
        self.rec=load('ocr.onnx')
        self.det=load('ocr-det.onnx')
        self.keys=['']+self.rec.get_modelmeta().custom_metadata_map['character'].splitlines()+[' ']
    def decode(self,crop):
        width=max(32,min(1280,round(48*crop.width/crop.height)))
        a=np.asarray(crop.resize((width,48),Image.Resampling.BILINEAR),dtype=np.float32)[:,:,::-1]
        z=self.rec.run(None,{self.rec.get_inputs()[0].name:(a.transpose(2,0,1)[None]/127.5-1).copy()})[0][0]
        idx=z.argmax(axis=1)
        ids=np.flatnonzero((idx!=0)&(idx!=np.roll(idx,1)))
        if not len(ids):return '',0
        return ''.join(self.keys[idx[i]] for i in ids),float(z[ids,idx[ids]].mean())
    def lines(self,im):
        w,h=im.size
        W=round(min(1280,w)/32)*32;H=max(32,round(h*W/w/32)*32)
        a=np.asarray(im.resize((W,H),Image.Resampling.BILINEAR),np.float32)[:,:,::-1]/255.
        a=(a-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
        z=self.det.run(None,{self.det.get_inputs()[0].name:a.transpose(2,0,1)[None].copy()})[0][0,0]
        mask=z>.34
        lab,_=ndimage.label(ndimage.maximum_filter(mask,size=(2,9)))
        parts=[]
        for dy,dx in ndimage.find_objects(lab):
            ht=dy.stop-dy.start;wd=dx.stop-dx.start
            if ht<6 or wd<ht*2.2:continue
            half=int(ht*.43);margin=int(ht*.46)
            box=(max(0,(dx.start-margin)*w//W),max(0,(dy.start-half)*h//H),min(w,(dx.stop+margin)*w//W),min(h,(dy.stop+half)*h//H))
            parts.append(box)
        for box in sorted(parts,key=lambda b:b[0]-b[2])[:4]:
            yield im.crop(box)
    def read(self,im,debug=False):
        if im.width<600 or im.height<260:return '',''
        w,h=im.size;band=min(h//4,max(84,h//7))
        stamp=cam=''
        for y in (0,h-band):
            for crop in self.lines(im.crop((0,y,w,y+band))):
                for x in [crop,ImageOps.invert(crop)]:
                    out,conf=self.decode(x)
                    if debug:print(out,round(conf,2),end=' / ')
                    if conf<.82:continue
                    s=out.strip().upper().replace(' ','').replace('：',':')
                    m=re.search(r'(20\d\d)[./-](\d\d)[./-](\d\d)[T-]?(\d\d):(\d\d):(\d\d)',s)
                    if m and not stamp:
                        try:stamp=datetime(*map(int,m.groups())).isoformat()
                        except ValueError:pass
                    c=re.search(r'(?:CAM|CH|IPC)[-_:]?([0-9O]{1,3})(?![0-9O])',out.upper().strip())
                    if c and not cam:cam='CAM-%02d'%int(c[1].replace('O','0'))
                    if c or m:break
                if stamp and cam:break
        return stamp,cam

if __name__=='__main__':
    model=CornerReader()
    for path in sorted(Path('../cctv_test_images').glob('*.jpg')):
        print(path.name[:7],model.read(Image.open(path).convert('RGB'),True))
